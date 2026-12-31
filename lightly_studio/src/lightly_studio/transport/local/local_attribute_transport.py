"""Attribute transport that calls the services and resolvers in the same process."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeDefinition,
    AttributeWithOptions,
)
from lightly_studio.resolvers import attribute_resolver
from lightly_studio.services import attribute_service


class LocalAttributeTransport:
    """Implements `AttributeTransport` with the database of this process."""

    def add(self, dataset_id: UUID, definitions: Sequence[AttributeDefinition]) -> AddedAttributes:
        """Add the attributes that a dataset does not have, and the options that it misses."""
        # Other threads also commit the persistent session, which can save a part of a failed call.
        with db_manager.session() as session:
            return attribute_service.add_attributes(
                session=session, dataset_id=dataset_id, definitions=definitions
            )

    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset with their options in display order."""
        return attribute_resolver.get_all_by_dataset_id(
            session=db_manager.persistent_session(), dataset_id=dataset_id
        )
