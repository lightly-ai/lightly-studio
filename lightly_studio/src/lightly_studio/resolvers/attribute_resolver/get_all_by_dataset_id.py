"""Get the attributes of a dataset."""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeOptionView,
    AttributeTable,
    AttributeWithOptions,
)


def get_all_by_dataset_id(session: Session, dataset_id: UUID) -> list[AttributeWithOptions]:
    """Get the attributes of a dataset with their options.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset.

    Returns:
        The attributes in the order of their creation, each with its options in display order.
    """
    attributes = session.exec(
        select(AttributeTable)
        .where(col(AttributeTable.dataset_id) == dataset_id)
        # A copy of the dataset has new IDs, but the same names. The name keeps the order equal.
        .order_by(col(AttributeTable.created_at), col(AttributeTable.name))
    ).all()
    if not attributes:
        return []
    options = session.exec(
        select(AttributeOptionTable)
        .join(
            AttributeTable,
            col(AttributeTable.attribute_id) == col(AttributeOptionTable.attribute_id),
        )
        .where(col(AttributeTable.dataset_id) == dataset_id)
        .order_by(col(AttributeOptionTable.position), col(AttributeOptionTable.attribute_option_id))
    ).all()
    options_by_attribute_id: defaultdict[UUID, list[AttributeOptionView]] = defaultdict(list)
    for option in options:
        options_by_attribute_id[option.attribute_id].append(
            AttributeOptionView(attribute_option_id=option.attribute_option_id, name=option.name)
        )
    return [
        AttributeWithOptions(
            attribute_id=attribute.attribute_id,
            name=attribute.name,
            options=options_by_attribute_id[attribute.attribute_id],
        )
        for attribute in attributes
    ]
