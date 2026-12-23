from __future__ import annotations

from uuid import uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.resolvers import evaluation_run_resolver
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.services.object_track_service import helpers
from tests.services.recording_service import track_dimensions_helpers as track_helpers
from tests.services.recording_service.track_dimensions_helpers import (
    OLD_SIZE,
    SECOND_NS,
    SOURCE_SIZE,
)
from tests.write_recorder.helpers import ListRecorder


def test_apply_track_dimensions(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)

    view = track_helpers.apply(session=db_session, setup=setup)

    assert view is not None
    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    assert set(cuboids) == {0, 1, 2, 4}
    for seq_number, (annotation, details) in cuboids.items():
        assert (details.sx, details.sy, details.sz) == SOURCE_SIZE
        assert annotation.sample_id == setup.annotation_ids[seq_number]
    assert {seq_number for seq_number, (_, d) in cuboids.items() if d.interpolated} == {1}
    assert view.changed_count == 3
    ids_by_tick = [setup.annotation_ids[seq_number] for seq_number in (0, 1, 2, 4)]
    assert [snapshot.annotation_id for snapshot in view.before] == ids_by_tick
    assert [snapshot.annotation_id for snapshot in view.after] == ids_by_tick
    assert view.before[0].cuboid.sx == OLD_SIZE[0]
    assert view.after[0].cuboid.sx == SOURCE_SIZE[0]


def test_apply_track_dimensions__names_the_changed_cuboids(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    setup = track_helpers.create_track(session=db_session)

    track_helpers.apply(session=db_session, setup=setup)

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_GEOMETRY
    # The cuboid of tick 4 is the source, so its size stays.
    changed_ids = {setup.annotation_ids[seq_number] for seq_number in (0, 1, 2)}
    assert action.changed_ids == {EntityType.ANNOTATION: changed_ids}


def test_apply_track_dimensions__no_change_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    setup = track_helpers.create_track(session=db_session)
    track_helpers.apply(session=db_session, setup=setup)
    list_recorder.actions.clear()

    view = track_helpers.apply(session=db_session, setup=setup)

    assert view is not None
    assert view.changed_count == 0
    assert view.after == view.before
    assert list_recorder.actions == []


def test_apply_track_dimensions__keeps_center_and_rotation(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    details = cuboids[0][1]
    details.px, details.py, details.pz = 10.0, -3.0, 0.5
    # A yaw of 180 degrees.
    details.qz, details.qw = 1.0, 0.0
    db_session.add(details)
    db_session.commit()

    track_helpers.apply(session=db_session, setup=setup)

    db_session.expire_all()
    details = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)[0][1]
    assert (details.sx, details.sy, details.sz) == SOURCE_SIZE
    assert (details.px, details.py, details.pz) == (10.0, -3.0, 0.5)
    assert (details.qx, details.qy, details.qz, details.qw) == (0.0, 0.0, 1.0, 0.0)


def test_apply_track_dimensions__interpolated_source(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)

    track_helpers.apply(session=db_session, setup=setup, source_seq_number=1)

    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    for _, details in cuboids.values():
        assert (details.sx, details.sy, details.sz) == OLD_SIZE
    assert cuboids[1][1].interpolated is True


def test_apply_track_dimensions__other_source_and_sequence_unchanged(
    db_session: Session,
) -> None:
    setup = track_helpers.create_track(session=db_session)
    other_ticks = helpers.add_sequence(
        session=db_session, scene=setup.scene, timestamps=[0, SECOND_NS]
    )
    other_ids = [
        helpers.add_cuboid(
            session=db_session,
            scene=setup.scene,
            tick_id=tick_id,
            track=setup.track,
            source=source,
        )
        for tick_id, source in ((setup.ticks[0], "pred"), (other_ticks[0], "gt"))
    ]

    track_helpers.apply(session=db_session, setup=setup)

    db_session.expire_all()
    unchanged = [
        annotation
        for annotation in helpers.track_cuboids(session=db_session, track=setup.track)
        if annotation.sample_id in other_ids
    ]
    assert len(unchanged) == 2
    for annotation in unchanged:
        assert annotation.cuboid_3d_details is not None
        details = annotation.cuboid_3d_details
        assert (details.sx, details.sy, details.sz) == OLD_SIZE


def test_apply_track_dimensions__source_cuboid_not_in_track(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    setup.annotation_ids[4] = uuid4()

    with pytest.raises(ValueError, match="not part of the track"):
        track_helpers.apply(session=db_session, setup=setup)


def test_apply_track_dimensions__unknown_sequence(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    setup.sequence_id = uuid4()

    assert track_helpers.apply(session=db_session, setup=setup) is None


def test_apply_track_dimensions__marks_evaluations_stale(
    db_session: Session, mocker: MockerFixture
) -> None:
    setup = track_helpers.create_track(session=db_session)
    spy = mocker.spy(evaluation_run_resolver, "mark_stale_by_collection_id")

    track_helpers.apply(session=db_session, setup=setup)

    spy.assert_called_once_with(session=db_session, collection_id=setup.source_id)


def test_apply_track_dimensions__no_change_keeps_evaluations(
    db_session: Session, mocker: MockerFixture
) -> None:
    setup = track_helpers.create_track(session=db_session)
    track_helpers.apply(session=db_session, setup=setup)
    spy = mocker.spy(evaluation_run_resolver, "mark_stale_by_collection_id")

    view = track_helpers.apply(session=db_session, setup=setup)

    assert view is not None
    assert view.changed_count == 0
    spy.assert_not_called()


def test_apply_track_dimensions__failed_stale_marking_keeps_sizes(
    db_session: Session, mocker: MockerFixture
) -> None:
    setup = track_helpers.create_track(session=db_session)
    mocker.patch.object(
        evaluation_run_resolver,
        "mark_stale_by_collection_id",
        side_effect=RuntimeError("Database error"),
    )

    with pytest.raises(RuntimeError, match="Database error"):
        track_helpers.apply(session=db_session, setup=setup)

    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    sizes = {
        seq_number: (details.sx, details.sy, details.sz)
        for seq_number, (_, details) in cuboids.items()
    }
    assert sizes == {0: OLD_SIZE, 1: OLD_SIZE, 2: OLD_SIZE, 4: SOURCE_SIZE}
