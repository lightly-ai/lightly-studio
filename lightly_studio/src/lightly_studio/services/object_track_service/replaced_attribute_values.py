"""Keep the attribute values of interpolated cuboids that new cuboids replace."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationCreate,
    AnnotationWithAttributeValuesCreate,
)
from lightly_studio.models.attribute import AttributeValueCreate
from lightly_studio.resolvers import attribute_value_resolver


def with_replaced_values(
    session: Session,
    creates: Sequence[AnnotationCreate],
    tick_id_by_replaced_id: Mapping[UUID, UUID],
) -> list[AnnotationCreate]:
    """Return the cuboids to create with the values set on the cuboids they replace.

    The values are not validated, because they are already stored in the same dataset.

    Args:
        session: The database session.
        creates: The cuboids to create.
        tick_id_by_replaced_id: The tick sample ID of each replaced cuboid. If a tick has more
            than one replaced cuboid, the first one that has a value for an attribute wins.

    Returns:
        The cuboids to create, in the same order.
    """
    replaced_ids = list(tick_id_by_replaced_id)
    position_by_id = {replaced_id: i for i, replaced_id in enumerate(replaced_ids)}
    values = attribute_value_resolver.get_by_sample_ids(session=session, sample_ids=replaced_ids)
    option_ids_by_tick_id: dict[UUID, dict[UUID, UUID]] = {}
    for value in sorted(values, key=lambda value: position_by_id[value.sample_id]):
        option_ids = option_ids_by_tick_id.setdefault(tick_id_by_replaced_id[value.sample_id], {})
        option_ids.setdefault(value.attribute_id, value.attribute_option_id)
    return [
        _with_values(create=create, option_ids=option_ids_by_tick_id[create.parent_sample_id])
        if create.parent_sample_id in option_ids_by_tick_id
        else create
        for create in creates
    ]


def _with_values(
    create: AnnotationCreate, option_ids: Mapping[UUID, UUID]
) -> AnnotationWithAttributeValuesCreate:
    """Return the cuboid to create with an option ID for each attribute ID."""
    return AnnotationWithAttributeValuesCreate(
        **create.model_dump(),
        attribute_values=[
            AttributeValueCreate(attribute_id=attribute_id, attribute_option_id=option_id)
            for attribute_id, option_id in option_ids.items()
        ],
    )
