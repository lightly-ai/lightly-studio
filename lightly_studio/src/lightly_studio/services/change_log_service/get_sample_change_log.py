"""Get the change log of one sample, with the annotation class names."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.change_log import (
    ChangeActionView,
    ChangeLogEntryView,
    ChangeRecordTable,
    ChangeRecordView,
)
from lightly_studio.resolvers import annotation_label_resolver, change_log_resolver
from lightly_studio.resolvers.change_log_resolver import ActionWithRecords
from lightly_studio.services.change_log_service import merge_change_log

_LABEL_ID_KEY = "annotation_label_id"


def get_sample_change_log(session: Session, sample_id: UUID) -> list[ChangeLogEntryView]:
    """Returns the changes of a sample, newest first.

    Consecutive edits of one annotation or caption by one person merge into one entry, see
    `merge_change_log`.

    Args:
        session: Database session.
        sample_id: The sample, for example an image.

    Returns:
        The entries with the records of the sample and the class names of the annotations.
    """
    history = change_log_resolver.get_by_owner_sample_id(session=session, owner_sample_id=sample_id)
    label_names = annotation_label_resolver.names_by_ids(
        session=session, ids=_label_ids(history=history)
    )
    actions = [_action_view(entry=entry, label_names=label_names) for entry in history]
    return merge_change_log.merge_change_log(actions=actions)


def _label_ids(history: Sequence[ActionWithRecords]) -> list[UUID]:
    label_ids = {
        snapshot[_LABEL_ID_KEY]
        for entry in history
        for record in entry.records
        for snapshot in (record.before, record.after)
        if snapshot is not None and _LABEL_ID_KEY in snapshot
    }
    return [UUID(label_id) for label_id in label_ids]


def _action_view(entry: ActionWithRecords, label_names: Mapping[str, str]) -> ChangeActionView:
    action = entry.action
    return ChangeActionView(
        action_id=action.action_id,
        created_at=action.created_at,
        actor_user_id=action.actor_user_id,
        actor_email=action.actor_email,
        source=action.source,
        action_type=action.action_type,
        group_id=action.group_id,
        reverts_action_id=action.reverts_action_id,
        records=[_record_view(record=record, label_names=label_names) for record in entry.records],
    )


def _record_view(record: ChangeRecordTable, label_names: Mapping[str, str]) -> ChangeRecordView:
    return ChangeRecordView(
        record_id=record.record_id,
        entity_type=record.entity_type,
        entity_id=record.entity_id,
        op=record.op,
        frame_index=record.frame_index,
        before=record.before,
        after=record.after,
        before_label_name=_label_name(snapshot=record.before, label_names=label_names),
        after_label_name=_label_name(snapshot=record.after, label_names=label_names),
    )


def _label_name(snapshot: dict[str, Any] | None, label_names: Mapping[str, str]) -> str | None:
    if snapshot is None or _LABEL_ID_KEY not in snapshot:
        return None
    return label_names.get(snapshot[_LABEL_ID_KEY])
