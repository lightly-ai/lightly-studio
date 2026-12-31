"""Attribute transport for a remote Studio server."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeDefinition,
    AttributeWithOptions,
)


class HttpAttributeTransport:
    """Implements `AttributeTransport` over HTTP. Attributes are not supported yet."""

    # TODO(Leonardo, 12/2026): Add the attributes on the server.
    def add(self, dataset_id: UUID, definitions: Sequence[AttributeDefinition]) -> AddedAttributes:
        """Add attributes to a dataset. Not supported over HTTP."""
        raise NotImplementedError("Attributes are not supported on a remote server.")

    # TODO(Leonardo, 12/2026): Get the attributes from the server.
    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset. Not supported over HTTP."""
        raise NotImplementedError("Attributes are not supported on a remote server.")
