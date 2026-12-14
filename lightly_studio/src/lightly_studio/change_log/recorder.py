"""The interface through which a write tells the change log what it changes.

A write runs in a block of the recorder. The recorder of a deployment that keeps a change log
compares the entities before and after the block, and keeps each change in its own tables. OSS
keeps no change log: its default recorder runs the block and does nothing else.

A deployment passes its recorder to `create_app` in `Replaceable.recorder`, and `create_app` sets
it for the process. The recorder is global to the process, because writes also come from jobs
and operator runs, outside a request.

The recorder of a deployment does not get these writes:
- A process that does not call `create_app` with the replacements of the deployment, for example
  a worker with its own entry point. Such a process calls `set_recorder` at startup.
- A script that connects to the database with `lightly_studio.connect()`. Its writes go through
  the recorder after the SDK sends them over HTTP.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override  # typing.override needs Python 3.12.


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


@dataclass
class _ProcessRecorder:
    """The recorder that all writes of this process report to."""

    recorder: ChangeRecorder


_process_recorder = _ProcessRecorder(recorder=NoRecorder())


def set_recorder(recorder: ChangeRecorder) -> None:
    """Sets the recorder of this process.

    `create_app` calls it with `Replaceable.recorder`. Call it yourself only in a process that
    does not call `create_app`.
    """
    _process_recorder.recorder = recorder


def get_recorder() -> ChangeRecorder:
    """Returns the recorder of this process."""
    return _process_recorder.recorder
