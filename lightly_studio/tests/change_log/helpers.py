"""A recorder for tests that keeps each action it records."""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override

from lightly_studio.change_log.action_type import ActionType
from lightly_studio.change_log.entity_type import EntityType
from lightly_studio.change_log.recorder import ChangeRecorder, RecordedAction


@dataclass
class ListedAction(RecordedAction):
    """One action that `ListRecorder` recorded.

    Attributes:
        session: The session of the writes.
        action_type: The kind of action.
        changed_ids: The IDs that the block named in `will_change`, by type.
        created_ids: The IDs that the block named in `did_create`, by type.
    """

    session: Session
    action_type: ActionType
    changed_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    created_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        self.changed_ids.setdefault(entity_type, set()).update(entity_ids)

    @override
    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        self.created_ids.setdefault(entity_type, set()).update(entity_ids)


class ListRecorder(ChangeRecorder):
    """Keeps each action whose block ends without an error.

    Attributes:
        actions: The recorded actions, in the order in which they ended.
    """

    def __init__(self) -> None:
        self.actions: list[ListedAction] = []

    @override
    @contextlib.contextmanager
    def record_action(self, session: Session, action_type: ActionType) -> Iterator[RecordedAction]:
        action = ListedAction(session=session, action_type=action_type)
        yield action
        self.actions.append(action)
