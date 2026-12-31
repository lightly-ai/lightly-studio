"""Transport protocol for attributes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeDefinition,
    AttributeWithOptions,
)


class AttributeTransport(Protocol):
    """Adds and gets the attributes that the annotations of a dataset can have."""

    def add(self, dataset_id: UUID, definitions: Sequence[AttributeDefinition]) -> AddedAttributes:
        """Add the attributes that a dataset does not have, and the options that it misses.

        Returns:
            The created attributes, and the number of existing attributes that got new options.

        Raises:
            ValueError: If a definition is not valid. Nothing changes then.
            NotImplementedError: Over HTTP, if the LightlyStudio server does not have the route.
            httpx.HTTPStatusError: Over HTTP, if the dataset does not exist.
        """

    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset with their options in display order.

        An unknown dataset gives an empty list locally, and a `NotFoundError` over HTTP.

        Raises:
            NotImplementedError: Over HTTP, if the LightlyStudio server does not have the route.
        """
