"""Metadata transport that calls the v1 REST API."""

from __future__ import annotations

import io
import math
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

import httpx

from lightly_studio.metadata import complex_metadata, metadata_arrow
from lightly_studio.models import metadata
from lightly_studio.models.sample_query import (
    MetadataBatchGetRequest,
    MetadataBatchGetResponse,
    MetadataQueryBody,
    MetadataRecordInput,
    MetadataUpdateRequest,
    SampleMetadataUpdate,
    SampleQueryRequest,
)
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.transport.remote import http_requests
from lightly_studio.utils import batching


class HttpMetadataTransport:
    """Implements `MetadataTransport` over HTTP.

    Writes send one request per batch of samples. A query reads one Arrow stream, one record
    batch at a time.
    """

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def get(self, sample_ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
        """Get the metadata of samples, in the order of `sample_ids`.

        A sample without metadata is not in the result. NaN and infinity come back as None.
        """
        metadata: dict[UUID, dict[str, Any]] = {}
        for batch in batching.batched(items=sample_ids, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path="/samples:batchGetMetadata",
                body=MetadataBatchGetRequest(sample_ids=batch).model_dump(mode="json"),
            )
            records = MetadataBatchGetResponse.model_validate(body).metadata
            metadata.update(
                {
                    sample_id: records[sample_id].to_values()
                    for sample_id in batch
                    if sample_id in records
                }
            )
        return metadata

    def query(
        self, collection_id: UUID, request: SampleQueryRequest, limit: int | None
    ) -> dict[UUID, dict[str, Any]]:
        """Get the metadata of the matching samples, in the order of the request.

        Raises:
            ValueError: If the server rejects the request with status 400 or 422.
            httpx.HTTPError: If the server fails, the collection does not exist, or the
                connection fails during the stream.
        """
        body = MetadataQueryBody(request=request, limit=limit)
        with http_requests.post_stream(
            client=self._client,
            path=f"/collections/{collection_id}/metadata:query",
            body=body.model_dump(mode="json"),
        ) as response:
            source = io.BufferedReader(http_requests.ResponseBody(response=response))
            return metadata_arrow.read_batches(source=source)

    def update(self, sample_metadata: Sequence[tuple[UUID, Mapping[str, Any]]]) -> None:
        """Merge new metadata into the metadata of samples.

        Raises:
            ValueError: If a value is NaN or infinity.
        """
        for batch in batching.batched(items=sample_metadata, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            request = MetadataUpdateRequest(
                samples=[
                    SampleMetadataUpdate(
                        sample_id=sample_id, metadata=_metadata_record(values=values)
                    )
                    for sample_id, values in batch
                ]
            )
            http_requests.post(
                client=self._client,
                path="/samples:updateMetadata",
                body=request.model_dump(mode="json"),
            )


def _metadata_record(values: Mapping[str, Any]) -> MetadataRecordInput:
    """Get the JSON form of metadata values. The schema keeps the type of a complex value.

    Raises:
        ValueError: If a value is NaN or infinity. JSON cannot keep these values.
    """
    if any(isinstance(value, float) and not math.isfinite(value) for value in values.values()):
        raise ValueError("NaN and infinity are not supported over HTTP.")
    return MetadataRecordInput(
        data={
            key: complex_metadata.serialize_complex_metadata(value=value)
            for key, value in values.items()
        },
        metadata_schema={key: metadata.get_type_name(value=value) for key, value in values.items()},
    )
