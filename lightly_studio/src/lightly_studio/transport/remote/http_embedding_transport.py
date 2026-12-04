"""Embedding transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx
import numpy as np
from numpy.typing import NDArray

from lightly_studio.embed import embedding_arrow, embedding_storage
from lightly_studio.transport.remote import http_requests

# The proxy of the server accepts at most 100 MB in one request.
_MAX_REQUEST_BYTES = 32 * 1024 * 1024
# Fewer samples keep each request short enough for the timeout of the client.
_MAX_SAMPLES_PER_REQUEST = 10_000
# A UUID string has 36 characters, and Arrow adds an offset of 4 bytes.
_SAMPLE_ID_BYTES = 40
_FLOAT32_BYTES = 4


class HttpEmbeddingTransport:
    """Implements `EmbeddingTransport` over HTTP. Sends one Arrow stream per batch of samples."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def add(
        self,
        collection_id: UUID,
        embedding_model_name: str,
        sample_ids: Sequence[UUID],
        embeddings: NDArray[np.floating[Any]],
    ) -> None:
        """Store embeddings that were computed outside of LightlyStudio.

        The requests are not atomic: if one request fails, the requests before it stay stored.

        Raises:
            ValueError: If the embeddings are not valid, or the server rejects a request.
        """
        embeddings_float32 = embedding_storage.validate_and_coerce_embeddings(
            sample_ids=list(sample_ids), embeddings=embeddings
        )
        embedding_dimension = embeddings_float32.shape[1]
        batch_size = _samples_per_request(embedding_dimension=embedding_dimension)
        for start in range(0, len(sample_ids), batch_size):
            end = start + batch_size
            http_requests.post_content(
                client=self._client,
                path=f"/collections/{collection_id}/embeddings",
                content=embedding_arrow.write_stream(
                    sample_ids=sample_ids[start:end], embeddings=embeddings_float32[start:end]
                ),
                media_type=embedding_arrow.MEDIA_TYPE,
                params={
                    "embedding_model_name": embedding_model_name,
                    "embedding_dimension": embedding_dimension,
                },
            )


def _samples_per_request(embedding_dimension: int) -> int:
    sample_bytes = _SAMPLE_ID_BYTES + embedding_dimension * _FLOAT32_BYTES
    return max(1, min(_MAX_SAMPLES_PER_REQUEST, _MAX_REQUEST_BYTES // sample_bytes))
