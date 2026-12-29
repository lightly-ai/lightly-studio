"""Transport protocol for attributes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from lightly_studio.models.attribute import AttributeDefinition, AttributeWithOptions


class AttributeTransport(Protocol):
    """Adds and gets the attributes that the annotations of a dataset can have."""

    def add(
        self, dataset_id: UUID, definitions: Sequence[AttributeDefinition]
    ) -> list[AttributeDefinition]:
        """Add the attributes that a dataset does not have, and the options that it misses.

        Returns:
            The definitions of the attributes that were created.

        Raises:
            ValueError: If a definition is not valid. Nothing changes then.
        """

    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset with their options in display order."""
