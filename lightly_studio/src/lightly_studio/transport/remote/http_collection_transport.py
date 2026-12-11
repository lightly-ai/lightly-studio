"""Collection transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import httpx

from lightly_studio.models.collection import (
    ChildCollectionGetOrCreateRequest,
    CollectionCreate,
    CollectionWithoutChildrenView,
    GroupComponentDefinition,
    GroupComponentsCreateRequest,
    SampleType,
)
from lightly_studio.models.mcap_group_component_definition import McapComponentView
from lightly_studio.transport.remote import http_requests


class HttpCollectionTransport:
    """Implements `CollectionTransport` over HTTP. Getting group components is not supported yet."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def create(self, collection: CollectionCreate) -> CollectionWithoutChildrenView:
        """Create a collection.

        Raises:
            ValueError: If the name exists under the same parent or the parent does not exist.
        """
        body = http_requests.post(
            client=self._client, path="/collections", body=collection.model_dump(mode="json")
        )
        return CollectionWithoutChildrenView.model_validate(body)

    def get_by_id(self, collection_id: UUID) -> CollectionWithoutChildrenView | None:
        """Get a collection by ID, or None if it does not exist."""
        body = http_requests.get(client=self._client, path=f"/collections/{collection_id}")
        return None if body is None else CollectionWithoutChildrenView.model_validate(body)

    def get_by_name(
        self, name: str, parent_collection_id: UUID | None
    ) -> CollectionWithoutChildrenView | None:
        """Get a collection by name under a parent, or None if it does not exist."""
        collections = self.get_all_by_parent(parent_collection_id=parent_collection_id, name=name)
        return collections[0] if collections else None

    def get_all_by_parent(
        self, parent_collection_id: UUID | None, name: str | None
    ) -> list[CollectionWithoutChildrenView]:
        """Get the child collections of a parent, sorted by creation time."""
        params = {"parent_collection_id": parent_collection_id, "name": name}
        body = http_requests.get(client=self._client, path="/collections", params=params)
        return [CollectionWithoutChildrenView.model_validate(item) for item in body]

    def get_or_create_child(
        self, collection_id: UUID, sample_type: SampleType, name: str | None
    ) -> UUID:
        """Get the child collection with a sample type, and create it if it does not exist.

        Raises:
            ValueError: If the parent does not exist or the name belongs to another sample type.
        """
        # A reader without the `collection.create` permission can still get an existing child.
        existing = self.get_by_name(
            name=name or sample_type.value.lower(), parent_collection_id=collection_id
        )
        if existing is not None and existing.sample_type == sample_type:
            return existing.collection_id
        request = ChildCollectionGetOrCreateRequest(sample_type=sample_type, name=name)
        body = http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}/children:getOrCreate",
            body=request.model_dump(mode="json"),
        )
        return CollectionWithoutChildrenView.model_validate(body).collection_id

    def create_group_components(
        self, parent_collection_id: UUID, components: Sequence[GroupComponentDefinition]
    ) -> dict[str, CollectionWithoutChildrenView]:
        """Create the component collections of a group collection.

        Raises:
            ValueError: If the parent does not exist or is not a group collection, if the parent
                has components, or if two components have the same name.
        """
        request = GroupComponentsCreateRequest(components=list(components))
        body = http_requests.post(
            client=self._client,
            path=f"/collections/{parent_collection_id}/components",
            body=request.model_dump(mode="json"),
        )
        return {
            name: CollectionWithoutChildrenView.model_validate(collection)
            for name, collection in body.items()
        }

    def get_group_components(
        self, parent_collection_id: UUID
    ) -> dict[str, CollectionWithoutChildrenView]:
        """Get the component collections of a group collection by component name."""
        body = http_requests.get(
            client=self._client, path=f"/collections/{parent_collection_id}/components"
        )
        if body is None:
            raise ValueError(f"Parent collection with id '{parent_collection_id}' does not exist.")
        return {
            name: CollectionWithoutChildrenView.model_validate(collection)
            for name, collection in body.items()
        }

    def get_mcap_components(self, group_collection_id: UUID) -> list[McapComponentView]:
        """Get the MCAP components of a group collection, in group component order."""
        body = http_requests.get(
            client=self._client, path=f"/collections/{group_collection_id}/mcap_components"
        )
        if body is None:
            raise ValueError(f"Group collection with id '{group_collection_id}' does not exist.")
        return [McapComponentView.model_validate(component) for component in body]
