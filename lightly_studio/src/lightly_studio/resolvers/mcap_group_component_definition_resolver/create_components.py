"""Implementation of create_components for MCAP group component definitions."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import (
    McapDataType,
    McapGroupComponentDefinitionTable,
)
from lightly_studio.resolvers import collection_resolver


def create_components(
    session: Session,
    group_collection_id: UUID,
    components: Sequence[tuple[str, McapDataType]],
) -> None:
    """Create the MCAP component collections of a group collection, with their MCAP definitions.

    The channel and the frame of each definition are left empty.

    Args:
        session: The database session.
        group_collection_id: The ID of the GROUP collection that holds the components.
        components: The name and the MCAP data type of each component, in order.

    Raises:
        ValueError: If the parent does not exist or is not a group collection, if the parent
            has components, or if two components have the same name.
    """
    component_collections = collection_resolver.create_group_components(
        session=session,
        parent_collection_id=group_collection_id,
        components=[(name, SampleType.MCAP) for name, _ in components],
    )
    session.add_all(
        McapGroupComponentDefinitionTable(
            collection_id=component_collections[name].collection_id,
            mcap_data_type=mcap_data_type,
        )
        for name, mcap_data_type in components
    )
    session.commit()
