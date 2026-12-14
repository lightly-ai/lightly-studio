"""Tag transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

import httpx

from lightly_studio.models.tag import (
    MAX_SAMPLE_IDS_PER_REQUEST,
    TagNamesBatchGetRequest,
    TagNamesBatchGetResponse,
    TagSplitRequest,
    TagSplitResponse,
    TagView,
)
from lightly_studio.transport.remote import http_requests
from lightly_studio.utils import batching

# The split of a large dataset can take longer than the read timeout of the client.
_SPLIT_TIMEOUT = httpx.Timeout(timeout=5.0, read=None)


class HttpTagTransport:
    """Implements `TagTransport` over HTTP. Most calls send one request per batch of samples."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def get_by_name(self, collection_id: UUID, tag_name: str) -> TagView | None:
        """Get a tag of a collection by name, or None if it does not exist."""
        body = http_requests.get(
            client=self._client,
            path=f"/collections/{collection_id}/tags",
            params={"name": tag_name},
        )
        return None if body is None else TagView.model_validate(body)

    def get_names_by_sample_ids(self, sample_ids: Sequence[UUID]) -> dict[UUID, list[str]]:
        """Get the sorted tag names of each sample. A sample without tags is not in the result."""
        tag_names: dict[UUID, list[str]] = {}
        for batch in batching.batched(items=sample_ids, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path="/samples:batchGetTagNames",
                body=TagNamesBatchGetRequest(sample_ids=batch).model_dump(mode="json"),
            )
            tag_names.update(TagNamesBatchGetResponse.model_validate(body).tag_names)
        return tag_names

    def add_to_samples(
        self, collection_id: UUID, tag_name: str, sample_ids: Sequence[UUID]
    ) -> None:
        """Add a tag to samples. Create the tag if it does not exist."""
        path = f"/collections/{collection_id}/tags:add"
        # One request without samples still creates the tag.
        for batch in _batches(ids=sample_ids) or [[]]:
            self._send(path=path, tag_name=tag_name, sample_ids=batch)

    def remove_from_samples(
        self, collection_id: UUID, tag_name: str, sample_ids: Sequence[UUID]
    ) -> None:
        """Remove a tag from samples. A tag that does not exist changes nothing."""
        path = f"/collections/{collection_id}/tags:remove"
        for batch in _batches(ids=sample_ids):
            self._send(path=path, tag_name=tag_name, sample_ids=batch)

    def split_samples(
        self,
        collection_id: UUID,
        sample_ids: Sequence[UUID],
        tag_sizes: Mapping[str, int],
        seed: int | None,
    ) -> dict[str, int]:
        """Assign each sample to exactly one of new tags, in the given relative sizes.

        Sends all sample IDs in one request, because the split needs all samples.

        Raises:
            ValueError: If the tag sizes are not valid, a tag exists, or there are no samples.
        """
        request = TagSplitRequest(sample_ids=list(sample_ids), tag_sizes=dict(tag_sizes), seed=seed)
        body = http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}/tags:split",
            body=request.model_dump(mode="json"),
            timeout=_SPLIT_TIMEOUT,
        )
        return TagSplitResponse.model_validate(body).tag_counts

    def _send(self, path: str, tag_name: str, sample_ids: list[str]) -> None:
        body = {"tag_name": tag_name, "sample_ids": sample_ids}
        http_requests.post(client=self._client, path=path, body=body)


def _batches(ids: Sequence[UUID]) -> list[list[str]]:
    return [
        [str(sample_id) for sample_id in ids[start : start + MAX_SAMPLE_IDS_PER_REQUEST]]
        for start in range(0, len(ids), MAX_SAMPLE_IDS_PER_REQUEST)
    ]
