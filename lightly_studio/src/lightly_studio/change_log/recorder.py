"""The interface through which a write reports its changes to the change log.

OSS keeps no change log: its default recorder ignores each change. A deployment that keeps a
change log sets its own recorder once at startup, with `set_recorder`. The recorder is global
to the process, so a write reaches it from a request, a job or an operator run.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from uuid import UUID

from pydantic import JsonValue
from sqlmodel import Session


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

    The change has no actor and no source. The recorder gets them from the entry point of
    the action, so a write does not pass them.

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
        """Keeps one change in the transaction of the write. Does not commit."""


class NoRecorder:
    """The recorder of OSS. It keeps no changes."""

    @property
    def is_recording(self) -> bool:
        """Always False."""
        return False

    def record(self, session: Session, change: Change) -> None:
        """Ignores the change."""


_recorder: ChangeRecorder = NoRecorder()


def set_recorder(recorder: ChangeRecorder) -> None:
    """Sets the recorder of this process. Call it once at startup."""
    global _recorder  # noqa: PLW0603
    _recorder = recorder


def get_recorder() -> ChangeRecorder:
    """Returns the recorder of this process."""
    return _recorder
