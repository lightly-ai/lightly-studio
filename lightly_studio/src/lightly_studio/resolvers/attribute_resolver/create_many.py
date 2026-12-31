"""Create attributes with their options."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.attribute import (
    AttributeDefinition,
    AttributeOptionTable,
    AttributeTable,
)


def create_many(
    session: Session, dataset_id: UUID, definitions: Sequence[AttributeDefinition]
) -> None:
    """Create attributes with their options in a dataset.

    The caller checks the definitions and commits the session, so that it can make more changes in
    the same transaction. See `attribute_service.add_attributes`.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset.
        definitions: The attributes to create. Attributes and options keep this order.
    """
    created_at = datetime.now(timezone.utc)
    attributes = [
        AttributeTable(
            dataset_id=dataset_id,
            name=definition.name,
            # The creation time gives the order of the attributes, so it must be different for each.
            created_at=created_at + timedelta(microseconds=index),
        )
        for index, definition in enumerate(definitions)
    ]
    session.add_all(attributes)
    # The options reference the attributes, and the session does not order inserts by foreign keys.
    session.flush()
    session.add_all(
        AttributeOptionTable(attribute_id=attribute.attribute_id, name=name, position=position)
        for attribute, definition in zip(attributes, definitions, strict=True)
        for position, name in enumerate(definition.option_names)
    )
    session.flush()
