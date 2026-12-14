"""The interface through which a write tells the change log what it changes.

A write runs in a block of the recorder. The recorder of a deployment that keeps a change log
compares the entities before and after the block, and keeps each change in its own tables. OSS
keeps no change log: its default recorder runs the block and does nothing else.

A deployment replaces `Replaceable.get_recorder`. Each request puts that recorder in its action
context, and a write gets it from there with `get_recorder`. An operator run and a job copy the
context of the request that starts them, so they use the same recorder.

A process with its own entry point, for example a worker, sets an action context with its
recorder. A script that connects to the database with `lightly_studio.connect()` does not reach
the recorder of a deployment. Its writes go through the recorder after the SDK sends them over
HTTP.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override  # typing.override needs Python 3.12.

from lightly_studio.change_log import action_context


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
        self, session: Session, action_type: str, annotation_ids: Sequence[UUID]
    ) -> AbstractContextManager[CreatedAnnotations]:
        """Keeps the changes that the block makes to annotations, as one action of a user.

        The block adds the IDs of the annotations that it creates to the yielded
        `CreatedAnnotations`. After the block, the recorder adds the changes to the session of
        the block and does not commit, so the caller commits right after the block. If the
        block raises, the recorder keeps nothing.

        Args:
            session: The session of the write.
            action_type: The kind of action, for example `annotation.update_geometry`.
            annotation_ids: The annotations that the block may update or delete.
        """


class NoRecorder(ChangeRecorder):
    """The recorder of OSS. It keeps no changes."""

    @override
    @contextmanager
    def track_annotations(
        self, session: Session, action_type: str, annotation_ids: Sequence[UUID]
    ) -> Iterator[CreatedAnnotations]:
        """Runs the block and keeps nothing."""
        yield CreatedAnnotations()


def get_recorder() -> ChangeRecorder:
    """Returns the recorder of the current action.

    Raises:
        RuntimeError: If no entry point set the action context.
    """
    return action_context.current_action_context().recorder


@contextmanager
def record_annotation_changes(
    session: Session, action_type: str, annotation_ids: Sequence[UUID] = ()
) -> Iterator[CreatedAnnotations]:
    """Reports the changes that the block makes to annotations as one action of a user.

    The block adds the IDs of the annotations that it creates to the yielded
    `CreatedAnnotations`. The recorder adds the change to the session after the block, so commit
    right after the block. If the block commits itself, the change is in the next commit. If the
    block raises, nothing is reported. Blocks cannot be nested, because the outer block would
    report the changes of the inner block again.

    Args:
        session: The session of the write.
        action_type: The kind of action, for example `annotation.update_geometry`.
        annotation_ids: The annotations that the block may update or delete.

    Raises:
        RuntimeError: If no entry point set the action context, or if another block is active.
    """
    change_recorder = get_recorder()
    with (
        _single_block(),
        change_recorder.track_annotations(
            session=session, action_type=action_type, annotation_ids=annotation_ids
        ) as created,
    ):
        yield created


_is_block_active: ContextVar[bool] = ContextVar("record_annotation_changes_active", default=False)


@contextmanager
def _single_block() -> Iterator[None]:
    if _is_block_active.get():
        raise RuntimeError("Another block of record_annotation_changes is active.")
    token = _is_block_active.set(True)
    try:
        yield
    finally:
        _is_block_active.reset(token)
