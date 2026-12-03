"""Add one change log action and its records to the session."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import insert
from sqlmodel import Session

from lightly_studio.change_log import action_context
from lightly_studio.models.change_log import (
    ChangeActionTable,
    ChangeEntityType,
    ChangeOp,
    ChangeRecordTable,
)
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot, CaptionSnapshot
from lightly_studio.models.collection import CollectionTable
from lightly_studio.utils import batching

Snapshot = AnnotationSnapshot | CaptionSnapshot

# A record row has 10 columns. 5000 rows keep one INSERT under the PostgreSQL limit of
# 65,535 bind parameters.
_INSERT_BATCH_SIZE = 5_000


def record_changes(
    session: Session,
    action_type: str,
    entity_type: ChangeEntityType,
    before: Mapping[UUID, Snapshot],
    after: Mapping[UUID, Snapshot],
) -> UUID | None:
    """Adds one action with a record for each entity whose snapshot changed.

    The actor comes from the current action context. The function does not commit.

    Args:
        session: Database session.
        action_type: The kind of action, for example `annotation.update_geometry`.
        entity_type: The kind of the entities.
        before: The snapshots before the action, by entity ID. An entity that the action
            created is not in it.
        after: The snapshots after the action, by entity ID. An entity that the action
            deleted is not in it.

    Returns:
        The ID of the action, or None if no entity changed. Then nothing is added.
    """
    changes = _get_changes(before=before, after=after)
    if not changes:
        return None
    first_snapshot = next(iter({**before, **after}.values()))
    action = _create_action(
        session=session, action_type=action_type, collection_id=first_snapshot.collection_id
    )
    session.add(action)
    rows = [
        {
            "action_id": action.action_id,
            "created_at": action.created_at,
            "owner_sample_id": (snapshot_after or snapshot_before).parent_sample_id,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "op": _get_op(before=snapshot_before, after=snapshot_after),
            "before": snapshot_before.to_json() if snapshot_before else None,
            "after": snapshot_after.to_json() if snapshot_after else None,
        }
        for entity_id, snapshot_before, snapshot_after in changes
    ]
    for batch in batching.batched(items=rows, batch_size=_INSERT_BATCH_SIZE):
        session.execute(insert(ChangeRecordTable), batch)
    return action.action_id


def _get_changes(
    before: Mapping[UUID, Snapshot], after: Mapping[UUID, Snapshot]
) -> list[tuple[UUID, Any, Any]]:
    changes = []
    for entity_id in {**before, **after}:
        snapshot_before = before.get(entity_id)
        snapshot_after = after.get(entity_id)
        if snapshot_before != snapshot_after:
            changes.append((entity_id, snapshot_before, snapshot_after))
    return changes


def _create_action(session: Session, action_type: str, collection_id: UUID) -> ChangeActionTable:
    context = action_context.current_action_context()
    collection = session.get(CollectionTable, collection_id)
    return ChangeActionTable(
        dataset_id=collection.dataset_id if collection else None,
        collection_id=collection_id,
        actor_user_id=context.actor_user_id,
        actor_email=context.actor_email,
        actor_role=context.actor_role,
        source=context.source,
        action_type=action_type,
        group_id=context.group_id,
    )


def _get_op(before: Snapshot | None, after: Snapshot | None) -> ChangeOp:
    if before is None:
        return ChangeOp.CREATE
    if after is None:
        return ChangeOp.DELETE
    return ChangeOp.UPDATE
