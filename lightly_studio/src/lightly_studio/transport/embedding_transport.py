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
        embeddings: NDArray[np.floating[Any]],
    ) -> None:
        """Store embeddings that were computed outside of LightlyStudio.

        N is the number of samples and D is the dimension of the embeddings.

        Args:
            collection_id: The ID of the collection of the samples.
            embedding_model_name: The embedding model. A new name creates the model. The
                default embedding model of the collection does not change.
            sample_ids: The samples, one for each row of `embeddings`.
            embeddings: The embeddings of shape (N, D).

        Raises:
            ValueError: If the embeddings are not valid, a sample ID is not unique, a sample is
                not in the collection, or the embedding model exists with a different dimension.
        """
