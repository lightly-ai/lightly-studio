"""Tests for reading the sensor data of one tick."""

from __future__ import annotations

import io
import uuid
from collections.abc import Collection, Iterator
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image
from pyarrow import ipc
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap.reader import McapFileReader
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.models.static_transform import StaticTransformCreate
from lightly_studio.resolvers import group_resolver, static_transform_resolver
from lightly_studio.services.recording_service import (
    get_camera_frame,
    get_tick_data,
    reader_cache,
    video_decoder_cache,
)
from lightly_studio.services.recording_service.get_tick_data import TickPayloadKind
from tests import helpers_resolvers
from tests.core.mcap import helpers as mcap_helpers
from tests.services.recording_service import tick_data_helpers


@pytest.fixture(autouse=True)
def clear_caches() -> Iterator[None]:
    reader_cache.clear()
    video_decoder_cache.clear()
    yield
    reader_cache.clear()
    video_decoder_cache.clear()


def test_get_tick_data(db_session: Session, tmp_path: Path) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)

    payloads = get_tick_data.get_tick_data(
        session=db_session,
        dataset_id=tick.dataset_id,
        sequence_id=tick.sequence_id,
        seq_number=0,
        camera_height=8,
    )

    assert payloads is not None
    point_cloud, camera = payloads
    assert (point_cloud.channel_id, point_cloud.kind, point_cloud.log_time_ns) == (
        tick.lidar_channel_id,
        TickPayloadKind.POINT_CLOUD,
        1_050_000_000,
    )
    with ipc.open_stream(io.BytesIO(point_cloud.data)) as stream:
        table = stream.read_all()
    assert table.column("x").to_pylist() == [1.0]
    assert table.schema.metadata[b"frame_id"] == mcap_helpers.LIDAR_FRAME_ID.encode()
    assert (camera.channel_id, camera.kind, camera.log_time_ns) == (
        tick.camera_channel_id,
        TickPayloadKind.CAMERA_JPEG,
        1_100_000_000,
    )
    # The frame at 1.1 s is the gray delta frame, decoded on top of the keyframe at 1.0 s.
    assert 96 < mcap_helpers.jpeg_mean_gray_level(camera.data) < 160
    assert Image.open(io.BytesIO(camera.data)).height == 8


def test_get_tick_data__unknown_tick(db_session: Session, tmp_path: Path) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)

    assert (
        get_tick_data.get_tick_data(
            session=db_session,
            dataset_id=tick.dataset_id,
            sequence_id=tick.sequence_id,
            seq_number=1,
        )
        is None
    )
    assert (
        get_tick_data.get_tick_data(
            session=db_session, dataset_id=uuid.uuid4(), sequence_id=tick.sequence_id, seq_number=0
        )
        is None
    )


def test_get_tick_data__decodes_each_channel_in_its_window(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    read_spy = mocker.spy(McapFileReader, "get_decoded_messages_in_windows")

    _get_tick(session=db_session, tick=tick)

    assert read_spy.call_args.kwargs["windows_ns"] == {
        tick.lidar_channel_id: (1_050_000_000, 1_050_000_000),
        tick.camera_channel_id: (1_000_000_000, 1_100_000_000),
    }


def test_get_tick_data__skips_a_cached_camera_jpeg(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    first = _get_tick(session=db_session, tick=tick)
    read_spy = mocker.spy(McapFileReader, "get_decoded_messages_in_windows")

    second = _get_tick(session=db_session, tick=tick)

    assert read_spy.call_args.kwargs["windows_ns"] == {
        tick.lidar_channel_id: (1_050_000_000, 1_050_000_000),
    }
    assert second == first


def test_get_tick_data__continues_the_camera_decoder(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    # Positions the decoder of the camera at the keyframe, as an earlier tick would.
    with McapFileReader(tmp_path / "recording.mcap") as reader:
        keyframe = reader.get_decoded_messages_in_range(
            channel_ids=[tick.camera_channel_id],
            start_time_ns=1_000_000_000,
            end_time_ns=1_000_000_000,
        )[tick.camera_channel_id]
    get_camera_frame.camera_jpeg(
        uri=str(tmp_path / "recording.mcap"),
        channel_id=tick.camera_channel_id,
        keyframe_log_time_ns=1_000_000_000,
        messages=keyframe,
        target_time_ns=1_000_000_000,
    )
    read_spy = mocker.spy(McapFileReader, "get_decoded_messages_in_windows")

    payloads = _get_tick(session=db_session, tick=tick)

    assert read_spy.call_args.kwargs["windows_ns"][tick.camera_channel_id] == (
        1_000_000_001,
        1_100_000_000,
    )
    assert 96 < mcap_helpers.jpeg_mean_gray_level(payloads[1].data) < 160


def test_get_tick_data__decoder_moved_on_reads_from_the_keyframe(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    # The hint skips the keyframe, but the camera has no decoder to continue.
    mocker.patch.object(get_camera_frame, "camera_read_start_ns", return_value=1_100_000_000)
    fallback_spy = mocker.spy(get_camera_frame, "camera_jpeg_from_keyframe")

    payloads = _get_tick(session=db_session, tick=tick)

    fallback_spy.assert_called_once()
    assert [payload.kind for payload in payloads] == [
        TickPayloadKind.POINT_CLOUD,
        TickPayloadKind.CAMERA_JPEG,
    ]
    assert 96 < mcap_helpers.jpeg_mean_gray_level(payloads[1].data) < 160


def test_get_tick_data__target_frame_id(db_session: Session, tmp_path: Path) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    # The lidar sits at (0, 1, 2) m in the base frame, not rotated.
    static_transform_resolver.create_many(
        session=db_session,
        rows=[
            StaticTransformCreate(
                recording_id=tick.sequence.recording_id,
                parent=mcap_helpers.BASE_FRAME_ID,
                child=mcap_helpers.LIDAR_FRAME_ID,
                qx=0.0,
                qy=0.0,
                qz=0.0,
                qw=1.0,
                tx=0.0,
                ty=1.0,
                tz=2.0,
            )
        ],
    )

    payloads = get_tick_data.get_tick_data(
        session=db_session,
        dataset_id=tick.dataset_id,
        sequence_id=tick.sequence_id,
        seq_number=0,
        target_frame_id=mcap_helpers.BASE_FRAME_ID,
    )

    assert payloads is not None
    with ipc.open_stream(io.BytesIO(payloads[0].data)) as stream:
        table = stream.read_all()
    # The point at (1, 2, 3) m from the lidar is at (1, 3, 5) m in the base frame.
    assert [table.column(axis).to_pylist() for axis in ("x", "y", "z")] == [[1.0], [3.0], [5.0]]
    assert table.schema.metadata[b"frame_id"] == mcap_helpers.BASE_FRAME_ID.encode()


def test_get_tick_data__tick_without_sensor_data(db_session: Session, tmp_path: Path) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    _add_tick(session=db_session, tick=tick, seq_number=1, sample_ids=set())

    payloads = get_tick_data.get_tick_data(
        session=db_session, dataset_id=tick.dataset_id, sequence_id=tick.sequence_id, seq_number=1
    )

    assert payloads == []


def test_get_tick_data__lidar_without_message(db_session: Session, tmp_path: Path) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    # The file has no lidar message at 1.06 s.
    lidar = helpers_resolvers.create_mcap(
        session=db_session,
        collection_id=tick.sequence.slots["pcl_front"].collection_id,
        channel_id=tick.lidar_channel_id,
        log_time_ns=1_060_000_000,
        keyframe_log_time_ns=None,
    )
    _add_tick(session=db_session, tick=tick, seq_number=1, sample_ids={lidar.sample_id})

    payloads = get_tick_data.get_tick_data(
        session=db_session, dataset_id=tick.dataset_id, sequence_id=tick.sequence_id, seq_number=1
    )

    assert payloads == []


def test_get_tick_data__camera_without_frame(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    tick = tick_data_helpers.create_tick(session=db_session, tmp_path=tmp_path)
    mocker.patch.object(get_camera_frame, "camera_jpeg", return_value=None)

    payloads = _get_tick(session=db_session, tick=tick)

    assert [payload.kind for payload in payloads] == [TickPayloadKind.POINT_CLOUD]


def _get_tick(
    session: Session, tick: tick_data_helpers.TickFixture
) -> list[get_tick_data.TickPayload]:
    payloads = get_tick_data.get_tick_data(
        session=session, dataset_id=tick.dataset_id, sequence_id=tick.sequence_id, seq_number=0
    )
    assert payloads is not None
    return payloads


def _add_tick(
    session: Session,
    tick: tick_data_helpers.TickFixture,
    seq_number: int,
    sample_ids: Collection[UUID],
) -> None:
    group_ids = group_resolver.create_many(
        session=session,
        collection_id=tick.sequence.group_collection.collection_id,
        groups=[sample_ids],
    )
    session.add(
        SampleSequenceLinkTable(
            sample_id=group_ids[0],
            sequence_sample_id=tick.sequence_id,
            seq_number=seq_number,
            timestamp_ns=tick_data_helpers.LIDAR_LOG_TIME_NS,
        )
    )
    session.commit()
