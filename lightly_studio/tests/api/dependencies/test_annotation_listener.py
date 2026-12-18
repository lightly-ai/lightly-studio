from __future__ import annotations

from collections.abc import Collection
from uuid import UUID, uuid4

from sqlmodel import Session

from lightly_studio.api.dependencies import annotation_listener


def test_get_annotation_listener__does_nothing(db_session: Session) -> None:
    annotation_listener.get_annotation_listener().annotations_changed(
        session=db_session, sample_ids=[uuid4()]
    )

    assert not db_session.new
    assert not db_session.dirty
    assert not db_session.deleted


def test_notify(db_session: Session) -> None:
    listener = _RecordingListener()
    sample_id = uuid4()

    annotation_listener.notify(
        listener=listener, session=db_session, sample_ids=[sample_id, sample_id]
    )

    assert listener.calls == [{sample_id}]


def test_notify__no_samples(db_session: Session) -> None:
    listener = _RecordingListener()

    annotation_listener.notify(listener=listener, session=db_session, sample_ids=[])

    assert listener.calls == []


class _RecordingListener:
    def __init__(self) -> None:
        self.calls: list[set[UUID]] = []

    def annotations_changed(self, session: Session, sample_ids: Collection[UUID]) -> None:  # noqa: ARG002
        self.calls.append(set(sample_ids))
