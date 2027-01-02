from __future__ import annotations

import pytest
from sqlmodel import Session, col, create_engine, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.resolvers import annotation_resolver
from tests.services.recording_service import sequence_track_helpers


def test_lock_by_object_track_id(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=2, covered=[0, 1])

    annotation_resolver.lock_by_object_track_id(session=db_session, object_track_id=setup.track_id)

    annotations = sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    assert [annotation.seq_number for annotation in annotations] == [0, 1]


@pytest.mark.postgres_only  # DuckDB has no row locks.
def test_lock_by_object_track_id__locks_only_the_track(
    db_session: Session, postgres_url: str
) -> None:
    locked = sequence_track_helpers.create_track(session=db_session, tick_count=2, covered=[0, 1])
    _, free_ids = sequence_track_helpers.create_sequence_with_cuboids(session=db_session)
    engine = create_engine(postgres_url)

    try:
        annotation_resolver.lock_by_object_track_id(
            session=db_session, object_track_id=locked.track_id
        )
        with Session(engine) as session:
            unlocked_ids = session.exec(
                select(AnnotationBaseTable.sample_id)
                .where(col(AnnotationBaseTable.parent_sample_id).is_not(None))
                .with_for_update(skip_locked=True)
            ).all()
    finally:
        engine.dispose()

    assert set(unlocked_ids) == set(free_ids)
