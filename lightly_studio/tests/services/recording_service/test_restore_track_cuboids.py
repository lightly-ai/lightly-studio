from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session

from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import recording_service
from tests.services.recording_service import track_dimensions_helpers as track_helpers
from tests.services.recording_service.track_dimensions_helpers import TrackSetup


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
