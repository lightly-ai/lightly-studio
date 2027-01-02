from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlalchemy import Engine, text
from sqlmodel import Session, col, create_engine, select

from lightly_studio.core.mcap.errors import TransformNotFoundError
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.dynamic_transform import DynamicTransformCreate
from lightly_studio.resolvers import (
    annotation_resolver,
    dynamic_transform_resolver,
    object_track_resolver,
)
from lightly_studio.services import recording_service
from lightly_studio.services.recording_service import world_poses
from lightly_studio.services.recording_service.world_poses import WorldPoses
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.services.recording_service import sequence_track_helpers
from tests.services.recording_service.sequence_track_helpers import TrackSetup
from tests.write_recorder import helpers
from tests.write_recorder.helpers import ListRecorder, LockingRecorder

_LOCK_TIMEOUT_S = 30
_LOCK_POLL_INTERVAL_S = 0.01


def test_extend_sequence_track__both_directions(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=8, covered=[3, 4])

    created = _extend(session=db_session, setup=setup, start=1, end=6)

    assert created == [1, 2, 5, 6]
    annotations = sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    assert [(a.seq_number, a.interpolated) for a in annotations] == [
        (1, False),
        (2, True),
        (3, False),
        (4, False),
        (5, True),
        (6, False),
    ]


def test_extend_sequence_track__copies_boundary_cuboid(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=4, covered=[1])

    _extend(session=db_session, setup=setup, start=0, end=3)

    cuboids = _cuboids_by_seq_number(session=db_session, setup=setup)
    assert set(cuboids) == {0, 1, 2, 3}
    assert len({cuboids[seq_number] for seq_number in cuboids}) == 1


def test_extend_sequence_track__interpolates_up_to_the_new_edge(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=4, covered=[0, 1])
    (boundary,) = [
        a
        for a in sequence_track_helpers.track_annotations(session=db_session, setup=setup)
        if a.seq_number == 1
    ]
    annotation = annotation_resolver.get_by_id(
        session=db_session, annotation_id=boundary.annotation_id
    )
    assert annotation is not None
    assert annotation.cuboid_3d_details is not None
    annotation_resolver.update_cuboid_3d(
        session=db_session,
        annotation_id=boundary.annotation_id,
        cuboid_3d=Cuboid3DCreate.model_validate(
            annotation.cuboid_3d_details.model_dump() | {"px": 4.0, "interpolated": True}
        ),
    )

    _extend(session=db_session, setup=setup, start=0, end=3)

    cuboids = _cuboids_by_seq_number(session=db_session, setup=setup)
    assert [cuboids[seq_number][0] for seq_number in range(4)] == pytest.approx(
        [1.0, 2.0, 3.0, 4.0]
    )


def test_extend_sequence_track__loads_transforms_of_the_new_ticks(
    db_session: Session, mocker: MockerFixture
) -> None:
    # Tick `n` has the timestamp 1_000 + n.
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=8, covered=[3, 4])
    load_world_poses = mocker.spy(world_poses, "load_world_poses")

    _extend(session=db_session, setup=setup, start=1, end=4)

    boundary_copy_call = load_world_poses.call_args_list[0]
    assert boundary_copy_call.kwargs["start_ns"] == 1_001
    assert boundary_copy_call.kwargs["end_ns"] == 1_003


def test_extend_sequence_track__copy_stands_still_in_the_world(db_session: Session) -> None:
    # Tick `n` has the timestamp 1_000 + n. The "odom" frame moves by 2 m along x
    # between tick 0 and tick 1 in the "map" frame.
    setup = sequence_track_helpers.create_track(
        session=db_session, tick_count=2, covered=[1], px=1.0
    )
    dynamic_transform_resolver.create_many(
        session=db_session,
        rows=[
            _odom_in_map(recording_id=setup.fixture.recording_id, timestamp_ns=1_000, tx=0.0),
            _odom_in_map(recording_id=setup.fixture.recording_id, timestamp_ns=1_001, tx=2.0),
        ],
    )

    _extend(session=db_session, setup=setup, start=0, end=1)

    # The drawn cuboid is at x=1 m in "odom" on tick 1, so at x=3 m in "map".
    cuboids = _cuboids_by_seq_number(session=db_session, setup=setup)
    assert cuboids[0][0] == pytest.approx(3.0)
    assert cuboids[1][0] == pytest.approx(1.0)


def test_extend_sequence_track__shrink_makes_new_edge_manual(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=7, covered=[3])
    _extend(session=db_session, setup=setup, start=0, end=6)

    assert _extend(session=db_session, setup=setup, start=1, end=4) == []

    annotations = sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    assert [(a.seq_number, a.interpolated) for a in annotations] == [
        (1, False),
        (2, True),
        (3, False),
        (4, False),
    ]


def test_extend_sequence_track__shrink_keeps_untouched_edge(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=5, covered=[0])
    _extend(session=db_session, setup=setup, start=0, end=4)
    _set_interpolated(session=db_session, setup=setup, seq_number=0)

    _extend(session=db_session, setup=setup, start=0, end=2)

    annotations = sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    assert [(a.seq_number, a.interpolated) for a in annotations] == [
        (0, True),
        (1, True),
        (2, False),
    ]


def test_extend_sequence_track__shrink_into_gap_adds_manual_edge(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=5, covered=[0, 4])

    assert _extend(session=db_session, setup=setup, start=2, end=4) == [2, 3]

    annotations = sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    assert [(a.seq_number, a.interpolated) for a in annotations] == [
        (2, False),
        (3, True),
        (4, False),
    ]


def test_extend_sequence_track__names_the_manual_copies(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=5, covered=[1])

    _extend(session=db_session, setup=setup, start=1, end=4)

    annotation_ids = _annotation_ids_by_seq_number(session=db_session, setup=setup)
    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_TRACK_EXTENT
    assert action.changed_ids == {}
    # The cuboids on tick 2 and 3 are interpolated.
    assert action.created_ids == {EntityType.ANNOTATION: {annotation_ids[4]}}


def test_extend_sequence_track__names_the_deleted_cuboids_and_the_new_edge(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=5, covered=[0])
    _extend(session=db_session, setup=setup, start=0, end=4)
    annotation_ids = _annotation_ids_by_seq_number(session=db_session, setup=setup)

    _extend(session=db_session, setup=setup, start=0, end=2)

    _, action = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_TRACK_EXTENT
    assert action.changed_ids == {EntityType.ANNOTATION: {annotation_ids[2]}}
    assert action.deleted_ids == {EntityType.ANNOTATION: {annotation_ids[3], annotation_ids[4]}}
    assert action.created_ids == {}


def test_extend_sequence_track__retry_creates_nothing(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=6, covered=[2])

    assert _extend(session=db_session, setup=setup, start=2, end=5) == [3, 4, 5]
    assert _extend(session=db_session, setup=setup, start=2, end=5) == []

    annotations = sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    assert [a.seq_number for a in annotations] == [2, 3, 4, 5]


def test_extend_sequence_track__inside_range_is_a_no_op(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=6, covered=[1, 4])

    # Tick 2 and 3 are a gap inside the track: only outward extension is supported.
    assert _extend(session=db_session, setup=setup, start=1, end=4) == []
    assert [
        a.seq_number
        for a in sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    ] == [1, 4]


def test_extend_sequence_track__rejects_unknown_ticks(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[1])

    with pytest.raises(ValueError, match="do not exist"):
        _extend(session=db_session, setup=setup, start=0, end=9)
    with pytest.raises(ValueError, match="must not be greater"):
        _extend(session=db_session, setup=setup, start=2, end=1)
    assert [
        a.seq_number
        for a in sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    ] == [1]


def test_extend_sequence_track__rejects_range_without_track_annotations(
    db_session: Session,
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=4, covered=[0, 3])

    with pytest.raises(ValueError, match="must retain at least one"):
        _extend(session=db_session, setup=setup, start=1, end=2)
    assert [
        a.seq_number
        for a in sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    ] == [0, 3]


def test_extend_sequence_track__rejects_unknown_track(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[1])
    other = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[1])

    with pytest.raises(ValueError, match="no annotations from this source"):
        recording_service.extend_sequence_track(
            session=db_session,
            dataset_id=setup.fixture.sequence_collection.dataset_id,
            sequence_id=setup.fixture.sample_id,
            track_id=other.track_id,
            annotation_source_id=setup.source_id,
            start_seq_number=0,
            end_seq_number=2,
        )


def test_extend_sequence_track__unknown_sequence(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[1])

    result = recording_service.extend_sequence_track(
        session=db_session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.group_collection.collection_id,
        track_id=setup.track_id,
        annotation_source_id=setup.source_id,
        start_seq_number=0,
        end_seq_number=2,
    )

    assert result is None


def test_extend_sequence_track__copy_keeps_position_without_transform(
    db_session: Session, mocker: MockerFixture
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=2, covered=[1])
    dynamic_transform_resolver.create_many(
        session=db_session,
        rows=[
            _odom_in_map(recording_id=setup.fixture.recording_id, timestamp_ns=1_000, tx=0.0),
            _odom_in_map(recording_id=setup.fixture.recording_id, timestamp_ns=1_001, tx=2.0),
        ],
    )
    mocker.patch.object(
        WorldPoses, "hold_in_world", side_effect=TransformNotFoundError("No chain.")
    )

    _extend(session=db_session, setup=setup, start=0, end=1)

    cuboids = _cuboids_by_seq_number(session=db_session, setup=setup)
    assert cuboids[0] == cuboids[1]


@pytest.mark.postgres_only  # DuckDB has no row locks.
def test_extend_sequence_track__no_deadlock_with_a_new_track(
    db_session: Session, postgres_url: str
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1, 2])
    removed_id = _annotation_ids_by_seq_number(session=db_session, setup=setup)[2]
    db_session.commit()
    engine = create_engine(postgres_url)

    def shorten_the_track() -> None:
        with Session(engine) as session:
            _extend(session=session, setup=setup, start=0, end=1)

    try:
        with (
            helpers.use_recorder(write_recorder=LockingRecorder()),
            ThreadPoolExecutor(max_workers=1) as executor,
            Session(engine) as session,
        ):
            # An edit that puts a cuboid on a new track locks the cuboid and then the dataset.
            session.exec(
                select(AnnotationBaseTable.sample_id)
                .where(col(AnnotationBaseTable.sample_id) == removed_id)
                .with_for_update()
            ).one()
            extent_update = executor.submit(shorten_the_track)
            _wait_until_a_session_is_blocked(engine=engine)
            object_track_resolver.create_with_next_number(
                session=session, dataset_id=setup.fixture.sequence_collection.dataset_id
            )
            extent_update.result(timeout=_LOCK_TIMEOUT_S)
    finally:
        engine.dispose()

    assert set(_annotation_ids_by_seq_number(session=db_session, setup=setup)) == {0, 1}


def _wait_until_a_session_is_blocked(engine: Engine) -> None:
    deadline = time.monotonic() + _LOCK_TIMEOUT_S
    while not _is_a_session_blocked(engine=engine):
        if time.monotonic() > deadline:
            raise TimeoutError("No session waited for a lock.")
        time.sleep(_LOCK_POLL_INTERVAL_S)


def _is_a_session_blocked(engine: Engine) -> bool:
    statement = text(
        "SELECT count(*) FROM pg_stat_activity WHERE cardinality(pg_blocking_pids(pid)) > 0"
    )
    with engine.connect() as connection:
        return bool(connection.execute(statement).scalar_one() > 0)


def _odom_in_map(recording_id: UUID, timestamp_ns: int, tx: float) -> DynamicTransformCreate:
    return DynamicTransformCreate(
        recording_id=recording_id,
        parent="map",
        child="odom",
        timestamp_ns=timestamp_ns,
        qx=0.0,
        qy=0.0,
        qz=0.0,
        qw=1.0,
        tx=tx,
        ty=0.0,
        tz=0.0,
    )


def _extend(session: Session, setup: TrackSetup, start: int, end: int) -> list[int] | None:
    return recording_service.extend_sequence_track(
        session=session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.sample_id,
        track_id=setup.track_id,
        annotation_source_id=setup.source_id,
        start_seq_number=start,
        end_seq_number=end,
    )


def _set_interpolated(session: Session, setup: TrackSetup, seq_number: int) -> None:
    (item,) = [
        a
        for a in sequence_track_helpers.track_annotations(session=session, setup=setup)
        if a.seq_number == seq_number
    ]
    annotation = annotation_resolver.get_by_id(session=session, annotation_id=item.annotation_id)
    assert annotation is not None
    assert annotation.cuboid_3d_details is not None
    annotation_resolver.update_cuboid_3d(
        session=session,
        annotation_id=item.annotation_id,
        cuboid_3d=Cuboid3DCreate.model_validate(
            annotation.cuboid_3d_details.model_dump() | {"interpolated": True}
        ),
    )


def _annotation_ids_by_seq_number(session: Session, setup: TrackSetup) -> dict[int, UUID]:
    return {
        item.seq_number: item.annotation_id
        for item in sequence_track_helpers.track_annotations(session=session, setup=setup)
    }


def _cuboids_by_seq_number(session: Session, setup: TrackSetup) -> dict[int, tuple[float, ...]]:
    cuboids: dict[int, tuple[float, ...]] = {}
    for item in sequence_track_helpers.track_annotations(session=session, setup=setup):
        annotation = annotation_resolver.get_by_id(
            session=session, annotation_id=item.annotation_id
        )
        assert annotation is not None
        assert annotation.cuboid_3d_details is not None
        details = annotation.cuboid_3d_details
        cuboids[item.seq_number] = (
            details.px,
            details.py,
            details.pz,
            details.qw,
            details.sx,
            details.sy,
            details.sz,
        )
    return cuboids
