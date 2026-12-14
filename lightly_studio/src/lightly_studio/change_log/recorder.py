"""The interface through which a write reports its changes to the change log.

OSS keeps no change log: its default recorder ignores each change. A deployment that keeps a
change log replaces `Replaceable.get_recorder`. Each request puts that recorder in its action
context, and a write gets it from there with `get_recorder`. An operator run and a job copy the
context of the request that starts them, so they use the same recorder.

A process with its own entry point, for example a worker, sets an action context with its
recorder. A script that connects to the database with `lightly_studio.connect()` does not reach
the recorder of a deployment. Its writes go through the recorder after the SDK sends them over
HTTP.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from uuid import UUID

from pydantic import JsonValue
from sqlmodel import Session

from lightly_studio.change_log import action_context


class ChangeOp(str, Enum):
    """What a change did to one entity."""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class ChangeEntityType(str, Enum):
    """The kind of entity that a change describes."""

    ANNOTATION = "annotation"
    CAPTION = "caption"


@dataclass(frozen=True)
class EntityChange:
    """The change of one entity, with the full entity before and after.

    Attributes:
        entity_type: The kind of the changed entity.
        entity_id: The ID of the changed entity.
        owner_sample_id: The sample whose history shows this change, for example the image of
            an annotation.
        op: What the change did to the entity.
        before: The entity before the change. None for a create.
        after: The entity after the change. None for a delete.
    """

    entity_type: ChangeEntityType
    entity_id: UUID
    owner_sample_id: UUID
    op: ChangeOp
    before: Mapping[str, JsonValue] | None
    after: Mapping[str, JsonValue] | None


@dataclass(frozen=True)
class Change:
    """One action of a user, for example "moved a box" or "added 10k annotations".

    The change has no actor and no source. The entry point of the action sets them in the
    action context, and the recorder reads them from there. All changes of one action have
    the same actor and source, so a write does not pass them.

    Attributes:
        action_type: The kind of action, for example `annotation.update_geometry`.
        collection_id: The collection of the changed entities.
        entities: The change of each entity that the action changed.
    """

    action_type: str
    collection_id: UUID
    entities: Sequence[EntityChange]


class ChangeRecorder(Protocol):
    """Keeps the changes that writes report."""

    @property
    def is_recording(self) -> bool:
        """Whether the recorder keeps the changes.

        A write that is not recorded can skip loading the entities before and after it.
        """

    def record(self, session: Session, change: Change) -> None:
        """Keeps one change in the transaction of the write. Does not commit.

        Call it before the write commits. Then the database saves the write and the change
        together, or neither of them.
        """


class NoRecorder:
    """The recorder of OSS. It keeps no changes."""

    @property
    def is_recording(self) -> bool:
        """Always False."""
        return False

    def record(self, session: Session, change: Change) -> None:
        """Ignores the change."""


def get_recorder() -> ChangeRecorder:
    """Returns the recorder of the current action.

    Raises:
        RuntimeError: If no entry point set the action context.
    """
    return action_context.current_action_context().recorder
