"""Sample transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any
from uuid import UUID

import httpx

from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleView
from lightly_studio.models.sample_query import (
    SampleInclude,
    SamplePage,
    SampleQueryRequest,
    SampleRecord,
)
from lightly_studio.transport.remote import http_requests

if TYPE_CHECKING:
    from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery


class HttpSampleTransport:
    """Implements `SampleTransport` over HTTP."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def get_by_ids(self, sample_ids: Sequence[UUID]) -> list[SampleView]:
        """Get samples by ID. Not supported over HTTP yet."""
        raise NotImplementedError("Getting samples by ID over HTTP is not supported yet.")

    def get_records(
        self, sample_type: SampleType, sample_ids: Sequence[UUID], include: Sequence[SampleInclude]
    ) -> list[SampleRecord]:
        """Get the records of samples by ID. Not supported over HTTP yet."""
        raise NotImplementedError("Getting sample records over HTTP is not supported yet.")

    def get_group_component(self, group_sample_id: UUID, key: str) -> SampleRecord | None:
        """Get the record of a group component. Not supported over HTTP yet."""
        raise NotImplementedError("Getting group components over HTTP is not supported yet.")

    def query(self, collection_id: UUID, request: SampleQueryRequest) -> SamplePage:
        """Get one page of the image samples of a collection that match a request."""
        body = http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}/samples:query",
            body=request.model_dump(mode="json"),
        )
        return SamplePage.model_validate(body)

    def iter_sql_records(
        self,
        collection_id: UUID,
        sample_type: SampleType,
        query: SqlSampleQuery,
        include: Sequence[SampleInclude],
    ) -> Iterator[list[SampleRecord]]:
        """Iterate over the records of a SQL query. Not supported over HTTP."""
        raise NotImplementedError("SQL queries over HTTP are not supported.")

    def get_sql_sample_ids(
        self, collection_id: UUID, sample_type: SampleType, query: SqlSampleQuery
    ) -> list[UUID]:
        """Get the sample IDs of a SQL query. Not supported over HTTP."""
        raise NotImplementedError("SQL queries over HTTP are not supported.")

    def get_image_ids_by_paths(
        self, collection_id: UUID, file_paths: Sequence[str]
    ) -> dict[str, UUID]:
        """Get the sample IDs of images by path. Not supported over HTTP yet."""
        raise NotImplementedError("Getting images by path over HTTP is not supported yet.")

    def get_video_ids_by_stems(self, collection_id: UUID) -> dict[str, UUID]:
        """Get the sample IDs of videos by stem. Not supported over HTTP yet."""
        raise NotImplementedError("Getting videos by stem over HTTP is not supported yet.")

    def update_fields(
        self, sample_type: SampleType, sample_fields: Sequence[tuple[UUID, Mapping[str, Any]]]
    ) -> None:
        """Set fields of samples. Not supported over HTTP yet."""
        raise NotImplementedError("Setting sample fields over HTTP is not supported yet.")
