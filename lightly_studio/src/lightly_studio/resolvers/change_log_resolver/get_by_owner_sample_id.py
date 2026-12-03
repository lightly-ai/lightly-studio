"""Get the change log of one sample."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.change_log import ChangeActionTable, ChangeRecordTable


@dataclass(frozen=True)
class ActionWithRecords:
    """One change log action and its records for one sample.

    Attributes:
        action: The action.
        records: The records of the action that the sample owns.
    """

    action: ChangeActionTable
    records: list[ChangeRecordTable]


def get_by_owner_sample_id(session: Session, owner_sample_id: UUID) -> list[ActionWithRecords]:
    """Returns the actions that changed a sample, newest first.

    Args:
        session: Database session.
        owner_sample_id: The sample, for example an image.

    Returns:
        Each action with the records of the sample.
    """
    records = session.exec(
        select(ChangeRecordTable)
        .where(col(ChangeRecordTable.owner_sample_id) == owner_sample_id)
        .order_by(col(ChangeRecordTable.created_at).desc())
    ).all()
    records_by_action_id: dict[UUID, list[ChangeRecordTable]] = {}
    for record in records:
        records_by_action_id.setdefault(record.action_id, []).append(record)
    actions = session.exec(
        select(ChangeActionTable).where(
            col(ChangeActionTable.action_id).in_(list(records_by_action_id))
        )
    ).all()
    action_by_id = {action.action_id: action for action in actions}
    return [
        ActionWithRecords(action=action_by_id[action_id], records=action_records)
        for action_id, action_records in records_by_action_id.items()
    ]
