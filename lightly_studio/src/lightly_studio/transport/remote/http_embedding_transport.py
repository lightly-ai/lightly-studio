"""Embedding transport that calls the v1 REST API."""

from __future__ import annotations

import io
from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx
import numpy as np
from numpy.typing import NDArray
from typing_extensions import Buffer  # collections.abc.Buffer needs Python 3.12.

from lightly_studio.embed import embedding_arrow, embedding_validation
from lightly_studio.errors import NotFoundError
from lightly_studio.models.sample_query import EmbeddingQueryBody, SampleQueryRequest
from lightly_studio.transport.remote import http_requests

# The proxy of the server accepts at most 100 MB in one request.
_MAX_REQUEST_BYTES = 32 * 1024 * 1024
# A UUID string has 36 characters, and Arrow adds an offset of 4 bytes.
_SAMPLE_ID_BYTES = 40
_FLOAT32_BYTES = 4


class HttpEmbeddingTransport:
    """Implements `EmbeddingTransport` over HTTP with Arrow streams.

    An upload sends one Arrow stream per batch of samples. A download reads one Arrow stream,
    one record batch at a time.
    """

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def add(
        self,
        collection_id: UUID,
        embedding_model_name: str,
        sample_ids: Sequence[UUID],
        embeddings: NDArray[np.number[Any]],
    ) -> None:
        """Store embeddings that were computed outside of LightlyStudio.

        Sends one request for each part of at most `embedding_arrow.MAX_SAMPLES_PER_STREAM`
        samples. The requests are not atomic: if one request fails, the requests before it stay
        stored. A retry with the same arguments is safe, because a sample that already has an
        embedding of the model keeps it.

        Raises:
            NotFoundError: If `sample_ids` is empty and the collection does not exist.
            ValueError: If the embeddings are not valid, an embedding is a zero vector, or the
                server rejects a request.
            httpx.HTTPStatusError: If the server answers with another error, for example 404
                for a collection that does not exist.
        """
        embeddings_float32 = embedding_validation.validate_and_coerce_embeddings(
            sample_ids=sample_ids, embeddings=embeddings
        )
        embedding_validation.check_no_zero_vectors(embeddings=embeddings_float32)
        if len(sample_ids) == 0:
            self._check_collection_exists(collection_id=collection_id)
            return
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

    def get(
        self,
        collection_id: UUID,
        embedding_model_name: str | None,
        request: SampleQueryRequest,
        limit: int | None,
    ) -> tuple[list[UUID], NDArray[np.float32]]:
        """Get the embeddings of the matching image samples, in the order of the request.

        Raises:
            ValueError: If the server rejects the request with status 400 or 422.
            httpx.HTTPError: If the server fails, the collection does not exist, or the
                connection fails during the stream.
        """
        body = EmbeddingQueryBody(
            request=request, limit=limit, embedding_model_name=embedding_model_name
        )
        with http_requests.post_stream(
            client=self._client,
            path=f"/collections/{collection_id}/embeddings:query",
            body=body.model_dump(mode="json"),
        ) as response:
            source = io.BufferedReader(_ResponseBody(response=response))
            return embedding_arrow.read_batches(source=source)

    def get_by_sample_ids(
        self,
        collection_id: UUID,
        embedding_model_name: str | None,
        sample_ids: Sequence[UUID],
    ) -> tuple[list[UUID], NDArray[np.float32]]:
        """Get the embeddings of samples by ID. Not supported over HTTP."""
        raise NotImplementedError("Getting embeddings by sample ID over HTTP is not supported.")

    def _check_collection_exists(self, collection_id: UUID) -> None:
        if http_requests.get(client=self._client, path=f"/collections/{collection_id}") is None:
            raise NotFoundError(f"Collection with ID {collection_id} not found.")


class _ResponseBody(io.RawIOBase):
    """A raw readable file of the body of a streamed response.

    Wrap it in `io.BufferedReader`, because pyarrow needs reads that fill the buffer.
    """

    def __init__(self, response: httpx.Response) -> None:
        self._chunks = (memoryview(chunk) for chunk in response.iter_bytes() if chunk)
        self._pending = memoryview(b"")

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Buffer) -> int:
        if not self._pending:
            self._pending = next(self._chunks, memoryview(b""))
        target = memoryview(buffer).cast("B")
        size = min(len(target), len(self._pending))
        target[:size] = self._pending[:size]
        self._pending = self._pending[size:]
        return size


def _samples_per_request(embedding_dimension: int) -> int:
    sample_bytes = _SAMPLE_ID_BYTES + embedding_dimension * _FLOAT32_BYTES
    return max(1, min(embedding_arrow.MAX_SAMPLES_PER_STREAM, _MAX_REQUEST_BYTES // sample_bytes))
