"""The listener of writes to annotations and its default."""

from __future__ import annotations

from collections.abc import Collection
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
