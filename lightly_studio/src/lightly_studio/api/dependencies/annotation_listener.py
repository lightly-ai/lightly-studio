"""The listener of writes to annotations and its default.

A deployment uses `AnnotationListener`, `get_annotation_listener` and `AnnotationListenerDep`:
it replaces `get_annotation_listener` to hear about writes. The other functions here are helpers
for the OSS routes that write annotations.

A service also reports its write to the write recorder (`write_recorder.recorder`). The two hooks
are separate, so a new annotation write calls both.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends
from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver


class AnnotationListener(Protocol):
    """Hears about the writes of the annotation routes.

    Only the routes that check `Action.ANNOTATION_WRITE` call the listener. Other writes that
    change annotations do not call it, for example deleting an annotation class, a sample, a
    collection or a dataset, merging or renaming annotation classes, imports, and background
    jobs that save predictions.
    """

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


def listens(listener: AnnotationListener) -> bool:
    """Return False for the listener that does nothing.

    A route skips reading the samples of a write when it returns False.
    """
    return not isinstance(listener, NoListener)


def notify(listener: AnnotationListener, session: Session, sample_ids: Iterable[UUID]) -> None:
    """Tell `listener` about a write to the annotations of `sample_ids`.

    A route calls it after its write succeeds. It does not call `listener` if `sample_ids` is
    empty.
    """
    unique_sample_ids = set(sample_ids)
    if unique_sample_ids:
        listener.annotations_changed(session=session, sample_ids=unique_sample_ids)


def notify_annotations(
    listener: AnnotationListener, session: Session, annotation_ids: Collection[UUID]
) -> None:
    """Tell `listener` about a write to the annotations `annotation_ids`.

    A route calls it after it creates or changes the annotations. IDs that do not exist are
    ignored.
    """
    if not listens(listener=listener):
        return
    notify(
        listener=listener,
        session=session,
        sample_ids=annotation_resolver.get_parent_sample_ids(
            session=session, annotation_ids=annotation_ids
        ),
    )


def notify_annotations_with_object_tracks(
    listener: AnnotationListener, session: Session, annotation_ids: Collection[UUID]
) -> None:
    """Tell `listener` about a write to `annotation_ids` that can change their object tracks.

    A route calls it after it creates or changes the annotations, if the write can also
    change other annotations of their tracks, for example a label change of a track or a
    cuboid interpolation. It reports the samples of all annotations of these tracks. IDs that
    do not exist are ignored.
    """
    if not listens(listener=listener):
        return
    notify(
        listener=listener,
        session=session,
        sample_ids=annotation_resolver.get_parent_sample_ids_with_object_tracks(
            session=session, annotation_ids=annotation_ids
        ),
    )


@contextmanager
def notify_on_success(
    listener: AnnotationListener, session: Session, annotation_ids: Collection[UUID]
) -> Iterator[None]:
    """Tell `listener` about a write to `annotation_ids` if the `with` block succeeds.

    Reads the parent samples before the block, so a block that deletes the annotations still
    reports them. An exception in the block skips the call.
    """
    if not listens(listener=listener):
        yield
        return
    parent_sample_ids = annotation_resolver.get_parent_sample_ids(
        session=session, annotation_ids=annotation_ids
    )
    yield
    notify(listener=listener, session=session, sample_ids=parent_sample_ids)


@contextmanager
def notify_with_object_tracks_on_success(
    listener: AnnotationListener,
    session: Session,
    annotation_ids: Collection[UUID],
    object_track_ids: Collection[UUID],
) -> Iterator[None]:
    """Tell `listener` about a write to `annotation_ids` and their tracks if the block succeeds.

    Reports the samples of all annotations of the tracks of `annotation_ids` and of
    `object_track_ids`, both before and after the block. A block that moves an annotation to
    another track can still change its previous track, for example with a class change of that
    track. A block that moves an annotation into a track and out again can change that track,
    so the caller passes each track that the block moves annotations to as `object_track_ids`.
    An exception in the block skips the call.
    """
    if not listens(listener=listener):
        yield
        return
    parent_sample_ids = _get_parent_sample_ids_of_tracks(
        session=session, annotation_ids=annotation_ids, object_track_ids=object_track_ids
    )
    yield
    parent_sample_ids |= _get_parent_sample_ids_of_tracks(
        session=session, annotation_ids=annotation_ids, object_track_ids=object_track_ids
    )
    notify(listener=listener, session=session, sample_ids=parent_sample_ids)


def _get_parent_sample_ids_of_tracks(
    session: Session, annotation_ids: Collection[UUID], object_track_ids: Collection[UUID]
) -> set[UUID]:
    return annotation_resolver.get_parent_sample_ids_with_object_tracks(
        session=session, annotation_ids=annotation_ids
    ) | annotation_resolver.get_parent_sample_ids_by_object_track_ids(
        session=session, object_track_ids=object_track_ids
    )
