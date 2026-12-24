"""Attribute transport for a remote Studio server."""

from __future__ import annotations

from uuid import UUID

from lightly_studio.models.attribute import AttributeWithOptions


class HttpAttributeTransport:
    """Implements `AttributeTransport` over HTTP. Attributes are not supported yet."""

    # TODO(Leonardo, 12/2026): Get the attributes from the server.
    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset. Not supported over HTTP."""
        raise NotImplementedError("Attributes are not supported on a remote server.")
