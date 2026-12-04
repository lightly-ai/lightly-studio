"""Embedding transport that calls the embedding storage in the same process."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from lightly_studio.database import db_manager
from lightly_studio.embed import embedding_storage


class LocalEmbeddingTransport:
    """Implements `EmbeddingTransport` with the persistent database session."""

    def add(
        self,
        collection_id: UUID,
        embedding_model_name: str,
        sample_ids: Sequence[UUID],
        embeddings: NDArray[np.floating[Any]],
    ) -> None:
        """Store embeddings that were computed outside of LightlyStudio."""
        embedding_storage.add_embeddings(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            embedding_model_name=embedding_model_name,
            sample_ids=list(sample_ids),
            embeddings=embeddings,
        )
