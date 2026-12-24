"""Attribute transport that calls the resolvers in the same process."""

from __future__ import annotations

from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.models.attribute import AttributeWithOptions
from lightly_studio.resolvers import attribute_resolver


class LocalAttributeTransport:
    """Implements `AttributeTransport` with the persistent database session."""

    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset with their options in display order."""
        return attribute_resolver.get_all_by_dataset_id(
            session=db_manager.persistent_session(), dataset_id=dataset_id
        )
