"""The listener of writes to annotations and its default."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends
from sqlmodel import Session


class AnnotationListener(Protocol):
    """Hears about writes to annotations."""

    def annotations_changed(self, session: Session, sample_ids: Collection[UUID]) -> None:
        """Hear about a write to annotations.

        `sample_ids` are the parent samples of the annotations that a write created, changed or
        deleted, in no order. Called after the write succeeds, in the request of the write. A
        listener that must not fail the write handles its own errors.
        """


class NoListener:
    """The listener that does nothing."""

    def annotations_changed(self, session: Session, sample_ids: Collection[UUID]) -> None:
        """Do nothing."""


def get_annotation_listener() -> AnnotationListener:
    """Return the listener that does nothing."""
    return NoListener()


AnnotationListenerDep = Annotated[AnnotationListener, Depends(get_annotation_listener)]


def notify(listener: AnnotationListener, session: Session, sample_ids: Iterable[UUID]) -> None:
    """Tell `listener` about a write to the annotations of `sample_ids`.

    A route calls it after its write succeeds. It does not call `listener` if `sample_ids` is
    empty.
    """
    unique_sample_ids = set(sample_ids)
    if unique_sample_ids:
        listener.annotations_changed(session=session, sample_ids=unique_sample_ids)
