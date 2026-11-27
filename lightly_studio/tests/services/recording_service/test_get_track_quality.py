from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap.transforms import TransformTree
from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.models.dynamic_transform import DynamicTransformCreate
from lightly_studio.models.track_quality import TrackQualityWarningRule
from lightly_studio.resolvers import (
    collection_resolver,
    dynamic_transform_resolver,
    sequence_resolver,
)
from lightly_studio.services import recording_service
from lightly_studio.services.recording_service import world_poses
from tests.services.object_track_service import helpers

_SECONDS: list[int | None] = [0, 1_000_000_000, 2_000_000_000, 3_000_000_000, 4_000_000_000]


def test_get_track_quality__values_and_warnings(db_session: Session) -> None:
    # Stored cuboids at x = 0, 1, 2, 3, 13 with 1 s between ticks: speed 1, 1, 1, 10.
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS)
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    for tick_id, px in zip(ticks, [0.0, 1.0, 2.0, 3.0, 13.0]):
        helpers.add_cuboid(session=db_session, scene=scene, tick_id=tick_id, track=track, px=px)

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    track_quality = result.tracks[0]
    assert track_quality.in_world_frame is False
    assert [v.speed_mps for v in track_quality.values] == pytest.approx([1.0, 1.0, 1.0, 10.0])
    assert [(w.rule, w.seq_number) for w in track_quality.warnings] == [
        (TrackQualityWarningRule.SPEED_SPIKE, 4)
    ]


def test_get_track_quality__skips_interpolated_cuboids(db_session: Session) -> None:
    # Stored at ticks 0 and 2, interpolated at tick 1.
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    for tick_id, px, interpolated in zip(ticks, [0.0, 1.0, 2.0], [False, True, False]):
        helpers.add_cuboid(
            session=db_session,
            scene=scene,
            tick_id=tick_id,
            track=track,
            px=px,
            interpolated=interpolated,
        )

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert [v.seq_number for v in result.tracks[0].values] == [2]


def test_get_track_quality__only_interpolated_cuboids(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    for tick_id in ticks:
        helpers.add_cuboid(
            session=db_session, scene=scene, tick_id=tick_id, track=track, interpolated=True
        )

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert result.tracks[0].values == []
    assert result.tracks[0].warnings == []


def test_get_track_quality__separates_annotation_sources(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    _add_cuboids_in_sources(session=db_session, scene=scene, ticks=ticks, track=track)

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert len(result.tracks) == 2
    gt_id = _source_id(session=db_session, scene=scene, name="gt")
    pred_id = _source_id(session=db_session, scene=scene, name="pred")
    assert {t.annotation_source_id for t in result.tracks} == {gt_id, pred_id}
    assert [len(t.values) for t in result.tracks] == [2, 2]


def test_get_track_quality__filters_annotation_source(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    _add_cuboids_in_sources(session=db_session, scene=scene, ticks=ticks, track=track)
    gt_id = _source_id(session=db_session, scene=scene, name="gt")

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
        annotation_source_id=gt_id,
    )

    assert result is not None
    assert [t.annotation_source_id for t in result.tracks] == [gt_id]


def test_get_track_quality__world_frame(db_session: Session) -> None:
    """An object stands still in `odom` while its frame `base_link` moves forward."""
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    dynamic_transform_resolver.create_many(
        session=db_session,
        rows=[
            DynamicTransformCreate(
                recording_id=scene.recording_id,
                parent="odom",
                child="base_link",
                timestamp_ns=timestamp_ns,
                qx=0.0,
                qy=0.0,
                qz=0.0,
                qw=1.0,
                tx=tx,
                ty=0.0,
                tz=0.0,
            )
            for timestamp_ns, tx in zip(_SECONDS[:3], (0.0, 5.0, 10.0))
            if timestamp_ns is not None
        ],
    )
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    # The frame moves 5 m per second, so the object is at 20, 15, 10 in that frame.
    for tick_id, px in zip(ticks, [20.0, 15.0, 10.0]):
        helpers.add_cuboid(
            session=db_session,
            scene=scene,
            tick_id=tick_id,
            track=track,
            px=px,
            frame_id="base_link",
        )

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    track_quality = result.tracks[0]
    assert track_quality.in_world_frame is True
    assert [v.speed_mps for v in track_quality.values] == pytest.approx([0.0, 0.0], abs=1e-6)


def test_get_track_quality__builds_one_transform_tree_per_tick(
    db_session: Session, mocker: MockerFixture
) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    _add_base_link_moving_in_odom(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    for number in (1, 2):
        track = helpers.create_track(session=db_session, scene=scene, number=number)
        for tick_id in ticks:
            helpers.add_cuboid(
                session=db_session, scene=scene, tick_id=tick_id, track=track, frame_id="base_link"
            )
    build_tree = mocker.patch.object(world_poses, "TransformTree", wraps=TransformTree)

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert [t.in_world_frame for t in result.tracks] == [True, True]
    # 2 tracks with 3 stored cuboids each, on 3 ticks.
    assert build_tree.call_count == 3


def test_get_track_quality__cuboid_without_timestamp(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(
        session=db_session, scene=scene, timestamps=[0, 1_000_000_000, None]
    )
    _add_base_link_moving_in_odom(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    for tick_id, px in zip(ticks, [20.0, 15.0, 10.0]):
        helpers.add_cuboid(
            session=db_session,
            scene=scene,
            tick_id=tick_id,
            track=track,
            px=px,
            frame_id="base_link",
        )

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    track_quality = result.tracks[0]
    assert track_quality.in_world_frame is False
    # In the stored frame, the object moves 5 m in 1 s.
    assert track_quality.values[0].speed_mps == pytest.approx(5.0)


def test_get_track_quality__frame_without_transform_to_the_world(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    _add_base_link_moving_in_odom(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    # No transform names `lidar`, so it cannot be mapped to `odom`.
    for tick_id, px, frame_id in zip(
        ticks, [20.0, 15.0, 10.0], ["base_link", "base_link", "lidar"]
    ):
        helpers.add_cuboid(
            session=db_session,
            scene=scene,
            tick_id=tick_id,
            track=track,
            px=px,
            frame_id=frame_id,
        )

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    track_quality = result.tracks[0]
    assert track_quality.in_world_frame is False
    assert [v.speed_mps for v in track_quality.values] == pytest.approx([5.0, 5.0])


def test_get_track_quality__first_frame_without_world_frame(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    _add_base_link_moving_in_odom(session=db_session, scene=scene, timestamps=_SECONDS[:3])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    for tick_id, px in zip(ticks, [20.0, 15.0, 10.0]):
        helpers.add_cuboid(
            session=db_session, scene=scene, tick_id=tick_id, track=track, px=px, frame_id="lidar"
        )

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    track_quality = result.tracks[0]
    assert track_quality.in_world_frame is False
    assert [v.speed_mps for v in track_quality.values] == pytest.approx([5.0, 5.0])


def test_get_track_quality__sequence_outside_dataset(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=_SECONDS[:3])

    result = recording_service.get_track_quality(
        session=db_session,
        dataset_id=uuid4(),
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is None


def _sequence_id(session: Session, tick_id: UUID) -> UUID:
    link = sequence_resolver.get_links_by_sample_ids(session=session, sample_ids={tick_id})[tick_id]
    return link.sequence_sample_id


def _source_id(session: Session, scene: helpers.Scene, name: str) -> UUID:
    source_id = collection_resolver.get_by_name(
        session=session, name=name, parent_collection_id=scene.group_collection_id
    )
    assert source_id is not None
    return source_id


def _add_base_link_moving_in_odom(
    session: Session, scene: helpers.Scene, timestamps: list[int | None]
) -> None:
    """`base_link` moves forward in `odom` by 5 m per second."""
    dynamic_transform_resolver.create_many(
        session=session,
        rows=[
            DynamicTransformCreate(
                recording_id=scene.recording_id,
                parent="odom",
                child="base_link",
                timestamp_ns=timestamp_ns,
                qx=0.0,
                qy=0.0,
                qz=0.0,
                qw=1.0,
                tx=5.0 * index,
                ty=0.0,
                tz=0.0,
            )
            for index, timestamp_ns in enumerate(timestamps)
            if timestamp_ns is not None
        ],
    )


def _add_cuboids_in_sources(
    session: Session, scene: helpers.Scene, ticks: list[UUID], track: ObjectTrackTable
) -> None:
    for source in ("gt", "pred"):
        for tick_id in ticks:
            helpers.add_cuboid(
                session=session, scene=scene, tick_id=tick_id, track=track, source=source
            )
