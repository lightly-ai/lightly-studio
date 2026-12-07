"""Transport protocol for sample embeddings."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol
from uuid import UUID

import numpy as np
from numpy.typing import NDArray


class EmbeddingTransport(Protocol):
    """Stores the embeddings of samples."""

    def add(
        self,
        collection_id: UUID,
        embedding_model_name: str,
        sample_ids: Sequence[UUID],
        embeddings: NDArray[np.number[Any]],
    ) -> None:
        """Store embeddings that were computed outside of LightlyStudio.

        A remote transport sends the embeddings in parts. If a part fails, the parts before it
        stay stored. A retry with the same arguments is safe, because a sample that already has
        an embedding of the model keeps it.

        N is the number of samples and D is the dimension of the embeddings.

        Args:
            collection_id: The ID of the collection of the samples.
            embedding_model_name: The embedding model. A new name creates the model. The
                default embedding model of the collection does not change.
            sample_ids: The samples, one for each row of `embeddings`.
            embeddings: The embeddings of shape (N, D).

        Raises:
            ValueError: If the embeddings are not valid, an embedding is a zero vector, a
                sample ID is not unique, a sample is not in the collection, an embedder computes
                the embedding model, or the embedding model exists with a different dimension.
        """
