"""Caption transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import httpx

from lightly_studio.models.caption import (
    CaptionAddRequest,
    CaptionAddResponse,
    CaptionBatchGetRequest,
    CaptionBatchGetResponse,
    CaptionCreate,
    CaptionDeleteRequest,
    CaptionView,
)
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.transport.remote import http_requests
from lightly_studio.utils import batching


class HttpCaptionTransport:
    """Implements `CaptionTransport` over HTTP.

    Sends one request per batch of at most `MAX_SAMPLE_IDS_PER_REQUEST` items.
    A failed batch keeps the changes of the earlier batches.
    """

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def get(self, parent_sample_ids: Sequence[UUID]) -> list[CaptionView]:
        """Get the captions of samples."""
        captions: list[CaptionView] = []
        for batch in batching.batched(
            items=parent_sample_ids, batch_size=MAX_SAMPLE_IDS_PER_REQUEST
        ):
            body = http_requests.post(
                client=self._client,
                path="/captions:batchGet",
                body=CaptionBatchGetRequest(parent_sample_ids=batch).model_dump(mode="json"),
            )
            captions.extend(CaptionBatchGetResponse.model_validate(body).captions)
        return captions

    def add(self, parent_collection_id: UUID, captions: Sequence[CaptionCreate]) -> list[UUID]:
        """Add captions to samples. Return the IDs of the new captions."""
        caption_ids: list[UUID] = []
        for batch in batching.batched(items=captions, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path=f"/collections/{parent_collection_id}/captions:add",
                body=CaptionAddRequest(captions=batch).model_dump(mode="json"),
            )
            caption_ids.extend(CaptionAddResponse.model_validate(body).caption_ids)
        return caption_ids

    def delete(self, caption_ids: Sequence[UUID]) -> None:
        """Delete captions by ID.

        Raises:
            ValueError: If a caption does not exist.
        """
        unique_ids = list(dict.fromkeys(caption_ids))
        for batch in batching.batched(items=unique_ids, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            http_requests.post(
                client=self._client,
                path="/captions:delete",
                body=CaptionDeleteRequest(caption_ids=batch).model_dump(mode="json"),
            )
