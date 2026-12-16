"""The interface through which a write tells the change log what it changes.

A write runs in a block of the recorder. The recorder of a deployment that keeps a change log
compares the objects before and after the block, and keeps each change in its own tables. OSS
keeps no change log: its default recorder runs the block and does nothing else.
"""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterator
from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override  # typing.override needs Python 3.12.

from lightly_studio.change_log.action_type import ActionType
from lightly_studio.change_log.entity_type import EntityType


class RecordedAction(Protocol):
    """One action of a user while its writes run. The writes name the objects that they touch.

    An action can touch objects of different types. A recorder ignores the types that it does not
    know.

    The writes can name an object more than once. The first call decides: the recorder keeps the
    state that it read then, and an object that the action created stays a created object.
    """

    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Names existing objects that the next writes may update or delete.

        Call it before the write, because the recorder reads the objects in this call. An object
        that does not change, or does not exist, gives no change.
        """

    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Names objects that the action created. Call it after the write."""


class ChangeRecorder(Protocol):
    """Keeps the changes that writes make."""

    def record_action(
        self, session: Session, action_type: ActionType
    ) -> AbstractContextManager[RecordedAction]:
        """Keeps the changes of the block as one action of a user.

        After the block, the recorder adds the changes to the session and does not commit. If
        the block raises, the recorder keeps nothing. An action without changes is not kept.

        The change log is best-effort. A block can commit its write before the recorder adds
        the changes. If the block or the recorder then fails, the write stays and the change
        log misses it. An error of the recorder also fails the request of the user. A
        recorder that must not stop a write flushes its changes in a savepoint and handles the
        error there. It must not roll back the session, because that also undoes the write.

        Args:
            session: The session of the writes.
            action_type: The kind of action.
        """


class NoRecorder(ChangeRecorder):
    """The recorder of OSS. It keeps no changes."""

    @override
    @contextlib.contextmanager
    def record_action(self, session: Session, action_type: ActionType) -> Iterator[RecordedAction]:
        """Runs the block and keeps nothing."""
        yield _UnrecordedAction()


class _UnrecordedAction(RecordedAction):
    """An action that nobody keeps."""

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Does nothing."""

    @override
    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Does nothing."""
