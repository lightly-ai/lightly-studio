from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session

from lightly_studio.api.dependencies import annotation_listener


def test_get_annotation_listener__does_nothing(db_session: Session) -> None:
    annotation_listener.get_annotation_listener().annotations_changed(
        session=db_session, sample_ids=[uuid4()]
    )

    assert not db_session.new
    assert not db_session.dirty
    assert not db_session.deleted
