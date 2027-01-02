from __future__ import annotations

from uuid import uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.resolvers import annotation_resolver, evaluation_run_resolver
from lightly_studio.services import recording_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.services.object_track_service import helpers
from tests.services.recording_service import track_dimensions_helpers as track_helpers
from tests.services.recording_service.track_dimensions_helpers import TrackSetup
from tests.write_recorder.helpers import ListRecorder


def test_restore_track_cuboids(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    original = _snapshots(session=db_session, setup=setup)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    applied = _snapshots(session=db_session, setup=setup)

    restored_before = _restore(session=db_session, setup=setup, cuboids=view.before)
    after_undo = _snapshots(session=db_session, setup=setup)
    restored_after = _restore(session=db_session, setup=setup, cuboids=view.after)
    after_redo = _snapshots(session=db_session, setup=setup)

    assert restored_before == 4
    assert restored_after == 4
    assert after_undo == original
    assert after_redo == applied


def test_restore_track_cuboids__names_the_restored_cuboids(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    list_recorder.actions.clear()

    _restore(session=db_session, setup=setup, cuboids=view.before[:2])

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_GEOMETRY
    restored_ids = {setup.annotation_ids[seq_number] for seq_number in (0, 1)}
    assert action.changed_ids == {EntityType.ANNOTATION: restored_ids}


def test_restore_track_cuboids__nothing_restored_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    setup = track_helpers.create_track(session=db_session)

    restored = _restore(session=db_session, setup=setup, cuboids=[])

    assert restored == 0
    assert list_recorder.actions == []


def test_restore_track_cuboids__skips_ticks_without_a_cuboid(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    annotation_resolver.delete_annotations_by_ids(
        session=db_session, annotation_ids=[setup.annotation_ids[2]]
    )

    restored = _restore(session=db_session, setup=setup, cuboids=view.before)

    assert restored == 3
    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    assert set(cuboids) == {0, 1, 4}
    assert cuboids[0][1].sx == view.before[0].cuboid.sx


def test_restore_track_cuboids__matches_cuboids_by_annotation_id(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    second_id = helpers.add_cuboid(
        session=db_session,
        scene=setup.scene,
        tick_id=setup.ticks[0],
        track=setup.track,
        px=5.0,
        size=(3.0, 1.0, 1.0),
    )
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    annotation_resolver.delete_annotations_by_ids(
        session=db_session, annotation_ids=[setup.annotation_ids[0]]
    )

    restored = _restore(session=db_session, setup=setup, cuboids=view.before)

    assert restored == 4
    db_session.expire_all()
    second = next(
        annotation
        for annotation in helpers.track_cuboids(session=db_session, track=setup.track)
        if annotation.sample_id == second_id
    )
    assert second.cuboid_3d_details is not None
    details = second.cuboid_3d_details
    assert (details.px, details.sx, details.sy, details.sz) == (5.0, 3.0, 1.0, 1.0)


def test_restore_track_cuboids__matches_recreated_cuboid_by_tick(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    annotation_resolver.delete_annotations_by_ids(
        session=db_session, annotation_ids=[setup.annotation_ids[1]]
    )
    helpers.add_cuboid(
        session=db_session,
        scene=setup.scene,
        tick_id=setup.ticks[1],
        track=setup.track,
        interpolated=True,
        size=(6.0, 2.0, 2.0),
    )

    restored = _restore(session=db_session, setup=setup, cuboids=view.before)

    assert restored == 4
    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    assert cuboids[1][1].sx == 4.0


def test_restore_track_cuboids__skips_tick_with_several_recreated_cuboids(
    db_session: Session,
) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    annotation_resolver.delete_annotations_by_ids(
        session=db_session, annotation_ids=[setup.annotation_ids[1]]
    )
    for _ in range(2):
        helpers.add_cuboid(
            session=db_session,
            scene=setup.scene,
            tick_id=setup.ticks[1],
            track=setup.track,
            interpolated=True,
            size=(6.0, 2.0, 2.0),
        )

    restored = _restore(session=db_session, setup=setup, cuboids=view.before)

    assert restored == 3
    tick_cuboids = helpers.cuboids_by_tick(session=db_session, track=setup.track)[setup.ticks[1]]
    details = [annotation.cuboid_3d_details for annotation in tick_cuboids]
    assert len(details) == 2
    assert all(detail is not None and detail.sx == 6.0 for detail in details)


@pytest.mark.parametrize(
    ("seq_number", "recreated_interpolated"),
    [
        # The interpolated cuboid of tick 1 gives way to a manual cuboid.
        (1, False),
        # The manual cuboid of tick 2 gives way to an interpolated cuboid.
        (2, True),
    ],
)
def test_restore_track_cuboids__skips_recreated_cuboid_of_other_kind(
    db_session: Session, seq_number: int, recreated_interpolated: bool
) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    annotation_resolver.delete_annotations_by_ids(
        session=db_session, annotation_ids=[setup.annotation_ids[seq_number]]
    )
    helpers.add_cuboid(
        session=db_session,
        scene=setup.scene,
        tick_id=setup.ticks[seq_number],
        track=setup.track,
        interpolated=recreated_interpolated,
        size=(6.0, 2.0, 2.0),
    )

    restored = _restore(session=db_session, setup=setup, cuboids=view.before)

    assert restored == 3
    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    details = cuboids[seq_number][1]
    assert (details.sx, details.interpolated) == (6.0, recreated_interpolated)


def test_restore_track_cuboids__restores_repeated_entry_once(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    first = view.before[0]
    repeated = first.model_copy(update={"cuboid": first.cuboid.model_copy(update={"sx": 5.0})})

    restored = _restore(session=db_session, setup=setup, cuboids=[*view.before, repeated])

    assert restored == 4
    cuboids = track_helpers.cuboids_by_seq_number(session=db_session, setup=setup)
    assert cuboids[0][1].sx == 5.0


def test_restore_track_cuboids__marks_evaluations_stale(
    db_session: Session, mocker: MockerFixture
) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    spy = mocker.spy(evaluation_run_resolver, "mark_stale_by_collection_id")

    _restore(session=db_session, setup=setup, cuboids=view.before)

    spy.assert_called_once_with(session=db_session, collection_id=setup.source_id)


def test_restore_track_cuboids__nothing_restored_keeps_evaluations(
    db_session: Session, mocker: MockerFixture
) -> None:
    setup = track_helpers.create_track(session=db_session)
    view = track_helpers.apply(session=db_session, setup=setup)
    assert view is not None
    annotation_resolver.delete_annotations_by_ids(
        session=db_session, annotation_ids=list(setup.annotation_ids.values())
    )
    spy = mocker.spy(evaluation_run_resolver, "mark_stale_by_collection_id")

    restored = _restore(session=db_session, setup=setup, cuboids=view.before)

    assert restored == 0
    spy.assert_not_called()


def test_restore_track_cuboids__unknown_sequence(db_session: Session) -> None:
    setup = track_helpers.create_track(session=db_session)
    setup.sequence_id = uuid4()

    assert _restore(session=db_session, setup=setup, cuboids=[]) is None


def _restore(session: Session, setup: TrackSetup, cuboids: list[TrackCuboidSnapshot]) -> int | None:
    return recording_service.restore_track_cuboids(
        session=session,
        dataset_id=setup.scene.dataset_id,
        sequence_id=setup.sequence_id,
        track_id=setup.track.object_track_id,
        annotation_source_id=setup.source_id,
        cuboids=cuboids,
    )


def _snapshots(session: Session, setup: TrackSetup) -> list[tuple[int, dict[str, object]]]:
    return [
        (
            seq_number,
            details.model_dump(exclude={"sample_id"}),
        )
        for seq_number, (_, details) in sorted(
            track_helpers.cuboids_by_seq_number(session=session, setup=setup).items()
        )
    ]
