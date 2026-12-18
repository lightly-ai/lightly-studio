"""Tests for encoding one point-cloud message as an Arrow IPC stream."""

from __future__ import annotations

import io
import uuid
from pathlib import Path

import pyarrow as pa
from pyarrow import ipc
from sqlmodel import Session

from lightly_studio.core.mcap.reader import McapFileReader
from lightly_studio.core.mcap.type_definitions import DecodedMessage, StaticTransform
from lightly_studio.services.recording_service import encode_point_cloud_message
from tests.core.mcap import helpers as mcap_helpers

LIDAR_LOG_TIME_NS = 1_050_000_000
# The lidar sits at (0, 1, 2) m in the base frame, not rotated.
BASE_TO_LIDAR = StaticTransform(
    parent_frame_id=mcap_helpers.BASE_FRAME_ID,
    child_frame_id=mcap_helpers.LIDAR_FRAME_ID,
    translation=(0.0, 1.0, 2.0),
    rotation=(0.0, 0.0, 0.0, 1.0),
    timestamp_ns=mcap_helpers.STATIC_TRANSFORM_LOG_TIME_NS,
)


def test_encode_point_cloud_message(db_session: Session, tmp_path: Path) -> None:
    table = _encode_lidar_message(session=db_session, tmp_path=tmp_path, target_frame_id=None)

    assert _point(table=table) == mcap_helpers.LIDAR_POINT_M
    assert table.schema.metadata[b"frame_id"] == mcap_helpers.LIDAR_FRAME_ID.encode()


def test_encode_point_cloud_message__target_frame(db_session: Session, tmp_path: Path) -> None:
    table = _encode_lidar_message(
        session=db_session, tmp_path=tmp_path, target_frame_id=mcap_helpers.BASE_FRAME_ID
    )

    # The point at (1, 2, 3) m from the lidar is at (1, 3, 5) m in the base frame.
    assert _point(table=table) == (1.0, 3.0, 5.0)
    assert table.schema.metadata[b"frame_id"] == mcap_helpers.BASE_FRAME_ID.encode()


def test_encode_point_cloud_message__no_transform_keeps_sensor_frame(
    db_session: Session, tmp_path: Path
) -> None:
    table = _encode_lidar_message(
        session=db_session, tmp_path=tmp_path, target_frame_id="unknown_frame"
    )

    assert _point(table=table) == mcap_helpers.LIDAR_POINT_M
    assert table.schema.metadata[b"frame_id"] == mcap_helpers.LIDAR_FRAME_ID.encode()


def _encode_lidar_message(
    session: Session, tmp_path: Path, target_frame_id: str | None
) -> pa.Table:
    """Encode the lidar message of a test recording and decode the Arrow stream."""
    mcap_path = mcap_helpers.write_mcap(path=tmp_path / "recording.mcap")
    with McapFileReader(mcap_path) as reader:
        arrow_stream = encode_point_cloud_message.encode_point_cloud_message(
            session=session,
            reader=reader,
            recording_id=uuid.uuid4(),
            message=_lidar_message(reader=reader),
            target_frame_id=target_frame_id,
            static_transforms=[BASE_TO_LIDAR],
        )
    with ipc.open_stream(io.BytesIO(arrow_stream)) as stream:
        return stream.read_all()


def _lidar_message(reader: McapFileReader) -> DecodedMessage:
    channel_ids = {topic.name: topic.channel_id for topic in reader.get_topics()}
    lidar_channel_id = channel_ids[mcap_helpers.LIDAR_POINTS_TOPIC]
    messages = reader.get_decoded_messages_in_range(
        channel_ids=[lidar_channel_id],
        start_time_ns=LIDAR_LOG_TIME_NS,
        end_time_ns=LIDAR_LOG_TIME_NS,
    )
    return messages[lidar_channel_id][0]


def _point(table: pa.Table) -> tuple[float, float, float]:
    return (
        table.column("x").to_pylist()[0],
        table.column("y").to_pylist()[0],
        table.column("z").to_pylist()[0],
    )
