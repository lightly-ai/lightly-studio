"""Recorders for tests, and a way to set one for a block."""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from sqlmodel import Session, col, select
from typing_extensions import override

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from lightly_studio.write_recorder.recorder import IdLookup, RecordedWrites, WriteRecorder


@dataclass(frozen=True)
class NamingCall:
    """One call of `will_change`, `will_delete` or `did_create`, with the IDs that it named."""

    method: Literal["will_change", "will_delete", "did_create"]
    entity_type: EntityType
    entity_ids: tuple[UUID, ...]


@dataclass
class ListedAction(RecordedWrites):
    """One write block that `ListRecorder` recorded.

    Attributes:
        session: The session of the writes.
        action_type: The kind of the write block.
        changed_ids: The IDs that the block named in `will_change`, by type.
        deleted_ids: The IDs that the block named in `will_delete`, by type.
        created_ids: The IDs that the block named in `did_create`, by type.
        calls: Each naming call of the block, in order.
    """

    session: Session
    action_type: ActionType
    changed_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    deleted_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    created_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    calls: list[NamingCall] = field(default_factory=list)

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        self._name(method="will_change", entity_type=entity_type, entity_ids=entity_ids)

    @override
    def will_delete(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        self._name(method="will_delete", entity_type=entity_type, entity_ids=entity_ids)

    @override
    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        self._name(method="did_create", entity_type=entity_type, entity_ids=entity_ids)

    def _name(
        self,
        method: Literal["will_change", "will_delete", "did_create"],
        entity_type: EntityType,
        entity_ids: Collection[UUID] | IdLookup,
    ) -> None:
        ids = tuple(recorder.resolve_ids(entity_ids=entity_ids))
        self.calls.append(NamingCall(method=method, entity_type=entity_type, entity_ids=ids))
        if not ids:
            return
        named_ids = {
            "will_change": self.changed_ids,
            "will_delete": self.deleted_ids,
            "did_create": self.created_ids,
        }[method]
        named_ids.setdefault(entity_type, set()).update(ids)


class ListRecorder(WriteRecorder):
    """Keeps each action whose block ends without an error.

    Attributes:
        actions: The recorded write blocks, in the order in which they ended.
    """

    def __init__(self) -> None:
        self.actions: list[ListedAction] = []

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        action = ListedAction(session=session, action_type=action_type)
        yield action
        self.actions.append(action)


class _LockingAction(ListedAction):
    """Locks the annotations that the block changes or deletes. PostgreSQL only."""

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        self._lock(entity_ids=recorder.resolve_ids(entity_ids=entity_ids))

    @override
    def will_delete(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        self._lock(entity_ids=recorder.resolve_ids(entity_ids=entity_ids))

    def _lock(self, entity_ids: Collection[UUID]) -> None:
        self.session.exec(
            select(AnnotationBaseTable.sample_id)
            .where(col(AnnotationBaseTable.sample_id).in_(entity_ids))
            .order_by(col(AnnotationBaseTable.sample_id))
            .with_for_update(key_share=True)
        ).all()


class LockingRecorder(WriteRecorder):
    """Locks the named annotations until the transaction ends, as a recorder may."""

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        yield _LockingAction(session=session, action_type=action_type)


class FailingRecorder(WriteRecorder):
    """Fails after the block, whether or not the block committed its write."""

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        with ListRecorder().record(session=session, action_type=action_type) as writes:
            yield writes
        raise RuntimeError("The recorder failed.")


@contextlib.contextmanager
def use_recorder(write_recorder: WriteRecorder) -> Iterator[None]:
    """Sets the recorder of the process for the block, then restores the recorder before it."""
    previous_recorder = recorder.get_recorder()
    recorder.set_recorder(write_recorder)
    try:
        yield
    finally:
        recorder.set_recorder(previous_recorder)
