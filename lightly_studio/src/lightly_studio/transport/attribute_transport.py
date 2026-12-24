"""Transport protocol for attributes."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from lightly_studio.models.attribute import AttributeWithOptions


class AttributeTransport(Protocol):
    """Gets the attributes that the annotations of a dataset can have."""

    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset with their options in display order."""
