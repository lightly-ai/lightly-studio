"""Get the stored attribute values of samples."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.database import db_array
from lightly_studio.models.attribute import AttributeValueTable


def get_by_sample_ids(session: Session, sample_ids: Sequence[UUID]) -> list[AttributeValueTable]:
    """Get the attribute values that are stored on samples.

    Args:
        session: The database session.
        sample_ids: The IDs of the samples.

    Returns:
        One value for each sample and attribute that has a stored value.
    """
    if not sample_ids:
        return []
    return list(
        session.exec(
            select(AttributeValueTable).where(
                db_array.in_array(column=col(AttributeValueTable.sample_id), values=sample_ids)
            )
        ).all()
    )
