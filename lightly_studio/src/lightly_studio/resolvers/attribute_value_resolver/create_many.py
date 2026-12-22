"""Store the attribute values of a sample."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.attribute import AttributeValueCreate, AttributeValueTable


def create_many(session: Session, sample_id: UUID, values: Sequence[AttributeValueCreate]) -> None:
    """Store attribute values on a sample that has no value for these attributes.

    Args:
        session: The database session.
        sample_id: The ID of the sample.
        values: The values to store, at most one for each attribute.
    """
    session.add_all(
        AttributeValueTable(
            sample_id=sample_id,
            attribute_id=value.attribute_id,
            attribute_option_id=value.attribute_option_id,
        )
        for value in values
    )
    session.commit()
