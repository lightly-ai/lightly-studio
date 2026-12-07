"""Transport protocol for sample embeddings."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from lightly_studio.models.sample_query import SampleQueryRequest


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

    def get(
        self,
        collection_id: UUID,
        embedding_model_name: str | None,
        request: SampleQueryRequest,
        limit: int | None,
    ) -> tuple[list[UUID], NDArray[np.float32]]:
        """Get the embeddings of the matching image samples, in the order of the request.

        N is the number of matching samples with an embedding of the model and D is the
        dimension of the model. A sample without an embedding of the model is left out. Both
        modes raise `ValueError` for an unknown embedding model. Remote mode rejects a query that
        is not an image query with `UnsupportedQueryError`, which local mode reads with SQL.

        Args:
            collection_id: The ID of the collection.
            embedding_model_name: The name of the embedding model. None uses the default
                embedding model of the collection.
            request: The filter, the sort and the offset of the samples. The `cursor` and the
                `limit` of the request are not used.
            limit: The maximum number of matching samples. None uses all.

        Returns:
            The N sample IDs and their embeddings, a float32 array of shape (N, D).

        Raises:
            ValueError: If the collection has no such embedding model.
            QueryExprError: If the filter or the sort uses an unknown field.
        """

    def get_by_sample_ids(
        self,
        collection_id: UUID,
        embedding_model_name: str | None,
        sample_ids: Sequence[UUID],
    ) -> tuple[list[UUID], NDArray[np.float32]]:
        """Get the embeddings of samples by ID, in the order of `sample_ids`.

        Only the local transport supports it. It is for the samples of a query that `get`
        cannot send, for example a query of videos. The result and errors are as in `get`.
        """
