"""Serve an embedder in this process to the clients that `connection.build_client` opens."""

from __future__ import annotations

import numpy as np
from fastapi.testclient import TestClient
from lightly_studio_serve import server
from lightly_studio_serve.embedder import Embedder, TextEmbedder
from lightly_studio_serve.types import EmbeddingResult, EmbeddingSpaceSpec
from pytest_mock import MockerFixture

from lightly_studio.embed.remote import connection


class ServerTextEmbedder(TextEmbedder):
    """Server-side text embedder that returns an all-ones vector for every text."""

    def __init__(self, space_key: str, dimension: int) -> None:
        self._spec = EmbeddingSpaceSpec(space_key=space_key, dimension=dimension)

    def embedding_space_spec(self) -> EmbeddingSpaceSpec:
        return self._spec

    def embed_text(self, texts: list[str]) -> EmbeddingResult:
        embeddings = np.ones((len(texts), self._spec.dimension), dtype=np.float32)
        return EmbeddingResult(embeddings=embeddings, kept_indices=list(range(len(texts))))


def serve(embedder: Embedder, mocker: MockerFixture, api_key: str | None = None) -> None:
    """Serve `embedder` to each client that `connection.build_client` opens.

    Args:
        embedder: The embedder that the server runs.
        mocker: The fixture that patches `connection.build_client`.
        api_key: The bearer token that the server requires, or None for no token.
    """
    mocker.patch.object(
        connection,
        "build_client",
        side_effect=lambda url: TestClient(
            server.create_app(embedder=embedder, api_key=api_key),
            base_url=url,
            follow_redirects=False,
        ),
    )
