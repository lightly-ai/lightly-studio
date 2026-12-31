"""Attribute transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import httpx

from lightly_studio.errors import NotFoundError
from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeAddRequest,
    AttributeDefinition,
    AttributeListResponse,
    AttributeWithOptions,
)
from lightly_studio.transport.remote import http_requests


class HttpAttributeTransport:
    """Implements `AttributeTransport` over HTTP."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def add(self, dataset_id: UUID, definitions: Sequence[AttributeDefinition]) -> AddedAttributes:
        """Add the attributes that a dataset does not have, and the options that it misses.

        Sends all definitions in one request, so an error adds nothing.
        """
        body = http_requests.post(
            client=self._client,
            path=f"/datasets/{dataset_id}/attributes:add",
            body=AttributeAddRequest(definitions=list(definitions)).model_dump(mode="json"),
        )
        return AddedAttributes.model_validate(body)

    def get_all(self, dataset_id: UUID) -> list[AttributeWithOptions]:
        """Get the attributes of a dataset with their options in display order."""
        body = http_requests.get(client=self._client, path=f"/datasets/{dataset_id}/attributes")
        if body is None:
            raise NotFoundError(f"Dataset with ID {dataset_id} not found.")
        return AttributeListResponse.model_validate(body).attributes
