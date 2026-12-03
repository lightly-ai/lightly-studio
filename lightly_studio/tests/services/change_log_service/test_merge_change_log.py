from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from lightly_studio.models.change_log import (
    ChangeActionView,
    ChangeEntityType,
    ChangeOp,
    ChangeRecordView,
    ChangeSource,
)
from lightly_studio.services.change_log_service import merge_change_log

TV = uuid4()
CHAIR = uuid4()
ANNA = uuid4()
BEN = uuid4()
BOX_A = {"x": 1}
BOX_B = {"x": 2}
BOX_C = {"x": 3}


def test_merge_change_log__folds_edits_of_one_object_from_first_before_to_last_after() -> None:
    newer = _action(minute=20, records=[_record(before=BOX_B, after=BOX_C)])
    older = _action(minute=0, records=[_record(before=BOX_A, after=BOX_B)])

    [entry] = merge_change_log.merge_change_log(actions=[newer, older])

    assert entry.entry_id == newer.action_id
    assert entry.action_ids == [newer.action_id, older.action_id]
    assert entry.created_at == newer.created_at
    assert entry.has_net_change
    [record] = entry.records
    assert record.op == ChangeOp.UPDATE
    assert record.before == BOX_A
    assert record.after == BOX_C


def test_merge_change_log__keeps_edits_apart_after_a_30_minute_gap() -> None:
    entries = merge_change_log.merge_change_log(
        actions=[
            _action(minute=31, records=[_record(after=BOX_B)]),
            _action(minute=0, records=[_record(after=BOX_A)]),
        ]
    )

    assert len(entries) == 2


def test_merge_change_log__merges_across_edits_of_other_objects() -> None:
    chair_edit = _action(minute=5, records=[_record(entity_id=CHAIR)])

    entries = merge_change_log.merge_change_log(
        actions=[_action(minute=10), chair_edit, _action(minute=0)]
    )

    assert [entry.records[0].entity_id for entry in entries] == [TV, CHAIR]
    assert len(entries[0].action_ids) == 2


def test_merge_change_log__keeps_edits_of_different_people_apart() -> None:
    entries = merge_change_log.merge_change_log(
        actions=[_action(minute=1, actor=BEN), _action(minute=0, actor=ANNA)]
    )

    assert len(entries) == 2


def test_merge_change_log__keeps_a_create_followed_by_edits_as_a_create() -> None:
    created = _action(
        minute=0,
        action_type="annotation.create",
        records=[_record(op=ChangeOp.CREATE, before=None, after=BOX_A)],
    )

    [entry] = merge_change_log.merge_change_log(
        actions=[_action(minute=1, records=[_record(after=BOX_B)]), created]
    )

    [record] = entry.records
    assert record.op == ChangeOp.CREATE
    assert record.before is None
    assert record.after == BOX_B
    assert entry.has_net_change


def test_merge_change_log__has_no_net_change_for_a_create_followed_by_a_delete() -> None:
    created = _action(
        minute=0,
        action_type="annotation.create",
        records=[_record(op=ChangeOp.CREATE, before=None, after=BOX_A)],
    )
    deleted = _action(
        minute=1,
        action_type="annotation.delete",
        records=[_record(op=ChangeOp.DELETE, before=BOX_A, after=None)],
    )

    [entry] = merge_change_log.merge_change_log(actions=[deleted, created])

    assert not entry.has_net_change
    assert entry.records[0].before is None
    assert entry.records[0].after is None


def test_merge_change_log__keeps_an_edit_followed_by_a_delete_as_a_delete() -> None:
    deleted = _action(
        minute=1,
        action_type="annotation.delete",
        records=[_record(op=ChangeOp.DELETE, before=BOX_B, after=None)],
    )

    [entry] = merge_change_log.merge_change_log(
        actions=[deleted, _action(minute=0, records=[_record(before=BOX_A, after=BOX_B)])]
    )

    [record] = entry.records
    assert record.op == ChangeOp.DELETE
    assert record.before == BOX_A
    assert record.after is None


def test_merge_change_log__starts_a_new_entry_after_a_delete() -> None:
    deleted = _action(
        minute=0,
        action_type="annotation.delete",
        records=[_record(op=ChangeOp.DELETE, before=BOX_A, after=None)],
    )
    restored = _action(
        minute=1,
        action_type="annotation.create",
        records=[_record(op=ChangeOp.CREATE, before=None, after=BOX_A)],
    )

    entries = merge_change_log.merge_change_log(actions=[restored, deleted])

    assert len(entries) == 2


def test_merge_change_log__has_no_net_change_when_an_object_ends_as_it_started() -> None:
    [entry] = merge_change_log.merge_change_log(
        actions=[
            _action(minute=1, records=[_record(before=BOX_B, after=BOX_A)]),
            _action(minute=0, records=[_record(before=BOX_A, after=BOX_B)]),
        ]
    )

    assert not entry.has_net_change


def test_merge_change_log__never_merges_a_bulk_action_and_closes_open_entries() -> None:
    bulk = _action(minute=1, records=[_record(entity_id=TV), _record(entity_id=CHAIR)])

    entries = merge_change_log.merge_change_log(
        actions=[_action(minute=2), bulk, _action(minute=0)]
    )

    assert [len(entry.action_ids) for entry in entries] == [1, 1, 1]
    assert len(entries[1].records) == 2


def test_merge_change_log__lists_each_action_type_once_oldest_first() -> None:
    [entry] = merge_change_log.merge_change_log(
        actions=[
            _action(minute=2, action_type="annotation.update_geometry"),
            _action(minute=1, action_type="annotation.update_label"),
            _action(minute=0, action_type="annotation.update_geometry"),
        ]
    )

    assert entry.action_types == ["annotation.update_geometry", "annotation.update_label"]


def test_merge_change_log__orders_entries_by_their_newest_action() -> None:
    tv_newest = _action(minute=10)
    chair = _action(minute=5, records=[_record(entity_id=CHAIR)])

    entries = merge_change_log.merge_change_log(actions=[tv_newest, chair, _action(minute=0)])

    assert [entry.entry_id for entry in entries] == [tv_newest.action_id, chair.action_id]


def _action(
    minute: int,
    records: list[ChangeRecordView] | None = None,
    actor: UUID = ANNA,
    action_type: str = "annotation.update_geometry",
) -> ChangeActionView:
    return ChangeActionView(
        action_id=uuid4(),
        created_at=datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc).replace(minute=minute),
        actor_user_id=actor,
        actor_email=None,
        source=ChangeSource.UI,
        action_type=action_type,
        group_id=None,
        reverts_action_id=None,
        records=records if records is not None else [_record()],
    )


def _record(
    entity_id: UUID = TV,
    op: ChangeOp = ChangeOp.UPDATE,
    before: dict[str, Any] | None = BOX_A,
    after: dict[str, Any] | None = BOX_B,
) -> ChangeRecordView:
    return ChangeRecordView(
        record_id=uuid4(),
        entity_type=ChangeEntityType.ANNOTATION,
        entity_id=entity_id,
        op=op,
        frame_index=None,
        before=before,
        after=after,
        before_label_name=None,
        after_label_name=None,
    )
