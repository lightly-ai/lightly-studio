"""Embedding transport that calls the embedding storage in the same process."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from lightly_studio.database import db_manager
from lightly_studio.embed import embedding_storage
from lightly_studio.errors import NotFoundError
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services import remote_embedder_service
from lightly_studio.services.sample_services import sample_query_service


class LocalEmbeddingTransport:
    """Implements `EmbeddingTransport` with the persistent database session."""

    def add(
        self,
        collection_id: UUID,
        embedding_model_name: str,
        sample_ids: Sequence[UUID],
        embeddings: NDArray[np.number[Any]],
    ) -> None:
        """Store embeddings that were computed outside of LightlyStudio."""
        embedding_storage.add_embeddings(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            embedding_model_name=embedding_model_name,
            sample_ids=sample_ids,
            embeddings=embeddings,
        )

    def get(
        self,
        collection_id: UUID,
        embedding_model_name: str | None,
        request: SampleQueryRequest,
        limit: int | None,
    ) -> tuple[list[UUID], NDArray[np.float32]]:
        """Get the embeddings of the matching samples, in the order of the request.

        Raises:
            NotFoundError: If the collection does not exist.
        """
        session = db_manager.persistent_session()
        collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
        if collection is None:
            raise NotFoundError(f"Collection with ID {collection_id} not found.")
        return embedding_storage.get_embeddings(
            session=session,
            collection_id=collection_id,
            embedding_model_name=embedding_model_name,
            sample_ids=sample_query_service.get_sample_ids(
                session=session,
                collection_id=collection_id,
                sample_type=collection.sample_type,
                request=request,
                limit=limit,
            ),
        )

    def get_by_sample_ids(
        self,
        collection_id: UUID,
        embedding_model_name: str | None,
        sample_ids: Sequence[UUID],
    ) -> tuple[list[UUID], NDArray[np.float32]]:
        """Get the embeddings of samples by ID, in the order of `sample_ids`."""
        return embedding_storage.get_embeddings(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            embedding_model_name=embedding_model_name,
            sample_ids=sample_ids,
        )

    def register_remote_embedder(self, dataset_id: UUID, url: str, api_key: str | None) -> None:
        """Store a remote embedding server for the embedding space that it produces."""
        remote_embedder_service.register_remote_embedder(
            session=db_manager.persistent_session(),
            dataset_id=dataset_id,
            url=url,
            api_key=api_key,
        )
