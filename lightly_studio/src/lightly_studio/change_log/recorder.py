"""The interface through which a write tells the change log what it changes.

A write runs in a block of the recorder. The recorder of a deployment that keeps a change log
compares the entities before and after the block, and keeps each change in its own tables. OSS
keeps no change log: its default recorder runs the block and does nothing else.
"""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterable, Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override  # typing.override needs Python 3.12.

from lightly_studio.change_log.action_type import AnnotationAction


@dataclass
class CreatedAnnotations:
    """The annotations that a block of `track_annotations` creates.

    The recorder cannot know their IDs before the block, so the block adds them.

    Attributes:
        annotation_ids: The IDs of the created annotations.
    """

    annotation_ids: set[UUID] = field(default_factory=set)

    def add(self, annotation_ids: Iterable[UUID]) -> None:
        """Adds the IDs of annotations that the block created."""
        self.annotation_ids.update(annotation_ids)


class ChangeRecorder(Protocol):
    """Keeps the changes that writes make."""

    def track_annotations(
        self,
        session: Session,
        action_type: AnnotationAction,
        annotation_ids: Collection[UUID],
    ) -> AbstractContextManager[CreatedAnnotations]:
        """Keeps the changes that the block makes to annotations, as one action of a user.

        The block adds the IDs of the annotations that it creates to the yielded
        `CreatedAnnotations`. After the block, the recorder adds the changes to the session of
        the block and does not commit, so the caller commits right after the block. If the
        block raises, the recorder keeps nothing.

        The change log is best-effort. A block can commit its write before the recorder adds
        the changes. If the block or the recorder then fails, the write stays and the change
        log misses it. An error of the recorder also fails the request of the user, so a
        recorder that must not stop a write handles its own errors.

        Args:
            session: The session of the write.
            action_type: The kind of action.
            annotation_ids: The annotations that the block may update or delete, in no order.
        """


class NoRecorder(ChangeRecorder):
    """The recorder of OSS. It keeps no changes."""

    @override
    @contextlib.contextmanager
    def track_annotations(
        self,
        session: Session,
        action_type: AnnotationAction,
        annotation_ids: Collection[UUID],
    ) -> Iterator[CreatedAnnotations]:
        """Runs the block and keeps nothing."""
        yield CreatedAnnotations()
