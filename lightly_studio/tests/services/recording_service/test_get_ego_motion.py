from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from lightly_studio.models.dynamic_transform import DynamicTransformCreate
from lightly_studio.resolvers import dynamic_transform_resolver, sequence_resolver
from lightly_studio.services import recording_service
from tests.services.object_track_service import helpers
from tests.services.object_track_service.helpers import Scene

_SECOND_NS = 1_000_000_000


def test_get_ego_motion(db_session: Session) -> None:
    # `base` moves 2 m in x per second in `odom`, 0.3 m above its origin.
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(
        session=db_session, scene=scene, timestamps=[0, _SECOND_NS, 2 * _SECOND_NS]
    )
    _add_base_poses(session=db_session, scene=scene, txs=[0.0, 2.0, 4.0])

    result = recording_service.get_ego_motion(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert (result.ego_frame_id, result.world_frame_id) == ("base", "odom")
    assert [value.speed_mps for value in result.values] == [
        None,
        pytest.approx(2.0),
        pytest.approx(2.0),
    ]
    assert [value.height_m for value in result.values] == pytest.approx([0.3, 0.3, 0.3])


def test_get_ego_motion__tick_far_from_the_transforms(db_session: Session) -> None:
    # The last tick is 5 s after the last pose, more than DYNAMIC_TRANSFORM_WINDOW_NS.
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(
        session=db_session, scene=scene, timestamps=[0, _SECOND_NS, 6 * _SECOND_NS]
    )
    _add_base_poses(session=db_session, scene=scene, txs=[0.0, 2.0])

    result = recording_service.get_ego_motion(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert [value.height_m is None for value in result.values] == [False, False, True]


def test_get_ego_motion__tick_without_timestamp(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, None])
    _add_base_poses(session=db_session, scene=scene, txs=[0.0])

    result = recording_service.get_ego_motion(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert [value.height_m is None for value in result.values] == [False, True]


def test_get_ego_motion__no_transforms(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, _SECOND_NS])

    result = recording_service.get_ego_motion(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is not None
    assert result.ego_frame_id is None
    assert result.values == []


def test_get_ego_motion__sequence_not_in_dataset(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0])

    result = recording_service.get_ego_motion(
        session=db_session,
        dataset_id=uuid4(),
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result is None


def _add_base_poses(session: Session, scene: Scene, txs: list[float]) -> None:
    """Store one `odom -> base` pose per second, at x = `txs` and z = 0.3."""
    dynamic_transform_resolver.create_many(
        session=session,
        rows=[
            DynamicTransformCreate(
                recording_id=scene.recording_id,
                parent="odom",
                child="base",
                timestamp_ns=index * _SECOND_NS,
                qx=0.0,
                qy=0.0,
                qz=0.0,
                qw=1.0,
                tx=tx,
                ty=0.0,
                tz=0.3,
            )
            for index, tx in enumerate(txs)
        ],
    )


def _sequence_id(session: Session, tick_id: UUID) -> UUID:
    link = sequence_resolver.get_links_by_sample_ids(session=session, sample_ids={tick_id})[tick_id]
    return link.sequence_sample_id
