"""Validation of sample embeddings before they are stored or uploaded."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import numpy as np
from numpy.typing import NDArray


def validate_and_coerce_embeddings(
    sample_ids: Sequence[UUID],
    embeddings: NDArray[np.number[Any]],
) -> NDArray[np.float32]:
    """Validate embeddings and coerce them to float32 before they are stored.

    Any numeric dtype (e.g. float64, int32) is safely cast to float32. Losing precision
    beyond float32 is expected and fine; overflowing to Inf is not. An empty batch, for example
    of shape (0, 0) from an embedder that drops all items of a chunk, passes after the shape
    and count checks.

    N is the number of samples and D is the dimension of the embeddings.

    Args:
        sample_ids: The N sample IDs, one for each row of `embeddings`.
        embeddings: The embeddings of shape (N, D) of a numeric dtype.

    Returns:
        The embeddings of shape (N, D) as float32.

    Raises:
        ValueError: If the embeddings are not a 2-D array, the number of embeddings does not
            match the number of sample IDs, or a sample ID is not unique. For N > 0 also if
            the embeddings are not numeric with at least one dimension and free of NaN/Inf
            (before or after the float32 cast).
    """
    if embeddings.ndim != 2:  # noqa: PLR2004
        raise ValueError(
            "Embeddings must be a 2-D array (one row per sample: shape "
            f"(num_samples, embedding_dimension)), got a {embeddings.ndim}-D array."
        )
    if embeddings.shape[0] != len(sample_ids):
        raise ValueError(
            f"Number of embeddings ({embeddings.shape[0]}) does not match number of "
            f"sample IDs ({len(sample_ids)})."
        )
    if len(set(sample_ids)) != len(sample_ids):
        raise ValueError("Each sample ID must be unique.")
    if len(sample_ids) == 0:
        return embeddings.astype(np.float32, copy=False)
    if embeddings.shape[1] == 0:
        raise ValueError("Embeddings must have at least one dimension.")
    if not (
        np.issubdtype(embeddings.dtype, np.floating) or np.issubdtype(embeddings.dtype, np.integer)
    ):
        raise ValueError(f"Embeddings must be numeric, got dtype {embeddings.dtype}.")

    embeddings_float32 = embeddings.astype(np.float32, copy=False)
    if not np.isfinite(embeddings_float32).all():
        raise ValueError("Embeddings must not contain NaN or infinite values.")
    return embeddings_float32


def check_no_zero_vectors(embeddings: NDArray[np.float32]) -> None:
    """Make sure that no embedding is a zero vector.

    The cosine distance to a zero vector is not defined, so similarity search cannot rank
    such a sample.

    N is the number of samples and D is the dimension of the embeddings.

    Args:
        embeddings: The embeddings of shape (N, D).

    Raises:
        ValueError: If the norm of an embedding is 0.
    """
    zero_rows = np.flatnonzero(np.linalg.norm(embeddings, axis=1) == 0)
    if len(zero_rows) > 0:
        raise ValueError(
            f"Embeddings must not be zero vectors, got {len(zero_rows)}. The first is in "
            f"row {zero_rows[0]}."
        )
