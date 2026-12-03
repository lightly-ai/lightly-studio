"""Merge consecutive edits of one entity into one change log entry."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from uuid import UUID

from lightly_studio.models.change_log import (
    ChangeActionView,
    ChangeLogEntryView,
    ChangeOp,
    ChangeRecordView,
)

MERGE_GAP = timedelta(minutes=30)


@dataclass
class _Entry:
    steps: list[ChangeActionView] = field(default_factory=list)
    """The actions of the entry, oldest first."""


def merge_change_log(actions: Sequence[ChangeActionView]) -> list[ChangeLogEntryView]:
    """Merges the consecutive edits of each entity into entries.

    The edits of one annotation or caption merge when one person made them from one source and
    each edit follows the previous one within `MERGE_GAP`. Edits of other entities in between do
    not stop the merge. An action that changes several entities is an entry of its own and ends
    the open entries of those entities. A delete ends the entry of its entity.

    Args:
        actions: The actions of one sample, newest first.

    Returns:
        The entries, newest first by their newest action.
    """
    entries: list[_Entry] = []
    open_entries: dict[UUID, _Entry] = {}
    for action in reversed(actions):
        if len(action.records) != 1:
            for record in action.records:
                open_entries.pop(record.entity_id, None)
            entries.append(_Entry(steps=[action]))
            continue
        entity_id = action.records[0].entity_id
        open_entry = open_entries.get(entity_id)
        if open_entry is not None and _continues(previous=open_entry.steps[-1], action=action):
            open_entry.steps.append(action)
            continue
        entry = _Entry(steps=[action])
        entries.append(entry)
        open_entries[entity_id] = entry
    entries.sort(key=lambda entry: entry.steps[-1].created_at, reverse=True)
    return [_entry_view(steps=entry.steps) for entry in entries]


def _continues(previous: ChangeActionView, action: ChangeActionView) -> bool:
    is_same_actor = (
        previous.actor_user_id == action.actor_user_id and previous.source == action.source
    )
    is_deleted = previous.records[0].op == ChangeOp.DELETE
    is_within_gap = action.created_at - previous.created_at <= MERGE_GAP
    return is_same_actor and not is_deleted and is_within_gap


def _entry_view(steps: Sequence[ChangeActionView]) -> ChangeLogEntryView:
    newest = steps[-1]
    records = newest.records if len(steps) == 1 else [_net_record(steps=steps)]
    return ChangeLogEntryView(
        entry_id=newest.action_id,
        action_ids=[step.action_id for step in reversed(steps)],
        action_types=list(dict.fromkeys(step.action_type for step in steps)),
        created_at=newest.created_at,
        actor_user_id=newest.actor_user_id,
        actor_email=newest.actor_email,
        source=newest.source,
        has_net_change=_has_net_change(records=records),
        records=records,
    )


def _net_record(steps: Sequence[ChangeActionView]) -> ChangeRecordView:
    first = steps[0].records[0]
    last = steps[-1].records[0]
    existed_before = first.op != ChangeOp.CREATE
    exists_after = last.op != ChangeOp.DELETE
    if not existed_before:
        op = ChangeOp.CREATE
    elif not exists_after:
        op = ChangeOp.DELETE
    else:
        op = ChangeOp.UPDATE
    return last.model_copy(
        update={
            "op": op,
            "before": first.before,
            "before_label_name": first.before_label_name,
        }
    )


def _has_net_change(records: Sequence[ChangeRecordView]) -> bool:
    return any(record.before != record.after for record in records)
