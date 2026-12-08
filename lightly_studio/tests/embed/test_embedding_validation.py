"""Tests for embedding validation."""

from __future__ import annotations

from uuid import uuid4

import numpy as np
import pytest

from lightly_studio.embed import embedding_validation

_EMBEDDING_DIMENSION = 3


def test_validate_and_coerce_embeddings() -> None:
    """A well-formed batch of embeddings passes validation unchanged."""
    sample_ids = [uuid4(), uuid4()]
    embeddings = np.zeros((2, _EMBEDDING_DIMENSION), dtype=np.float32)

    result = embedding_validation.validate_and_coerce_embeddings(
        sample_ids=sample_ids, embeddings=embeddings
    )

    assert result.dtype == np.float32
    np.testing.assert_array_equal(result, embeddings)


def test_validate_and_coerce_embeddings__empty_is_valid() -> None:
    result = embedding_validation.validate_and_coerce_embeddings(
        sample_ids=[], embeddings=np.zeros((0, _EMBEDDING_DIMENSION), dtype=np.float64)
    )

    assert result.shape == (0, _EMBEDDING_DIMENSION)
    assert result.dtype == np.float32


def test_validate_and_coerce_embeddings__rejects_non_2d_array() -> None:
    """A 0-D array raises a clear ValueError instead of TypeError from `len()`."""
    sample_ids = [uuid4()]
    embeddings = np.array(1.0, dtype=np.float32)

    with pytest.raises(ValueError, match=r"must be a 2-D array .* got a 0-D array"):
        embedding_validation.validate_and_coerce_embeddings(
            sample_ids=sample_ids, embeddings=embeddings
        )


def test_validate_and_coerce_embeddings__count_mismatch() -> None:
    """A different number of embeddings and sample IDs raises a clear error."""
    sample_ids = [uuid4(), uuid4()]
    embeddings = np.zeros((1, _EMBEDDING_DIMENSION), dtype=np.float32)

    with pytest.raises(ValueError, match=r"does not match number of sample IDs"):
        embedding_validation.validate_and_coerce_embeddings(
            sample_ids=sample_ids, embeddings=embeddings
        )


def test_validate_and_coerce_embeddings__duplicate_sample_id() -> None:
    sample_id = uuid4()
    embeddings = np.zeros((2, _EMBEDDING_DIMENSION), dtype=np.float32)

    with pytest.raises(ValueError, match=r"Each sample ID must be unique\."):
        embedding_validation.validate_and_coerce_embeddings(
            sample_ids=[sample_id, sample_id], embeddings=embeddings
        )


def test_validate_and_coerce_embeddings__empty_without_dimension_is_valid() -> None:
    """An embedder that drops all items of a chunk returns an array of shape (0, 0)."""
    result = embedding_validation.validate_and_coerce_embeddings(
        sample_ids=[], embeddings=np.empty((0, 0))
    )

    assert result.shape == (0, 0)
    assert result.dtype == np.float32


def test_validate_and_coerce_embeddings__zero_dimension() -> None:
    embeddings = np.zeros((1, 0), dtype=np.float32)

    with pytest.raises(ValueError, match=r"Embeddings must have at least one dimension\."):
        embedding_validation.validate_and_coerce_embeddings(
            sample_ids=[uuid4()], embeddings=embeddings
        )


@pytest.mark.parametrize("dtype", [np.float64, np.int32])
def test_validate_and_coerce_embeddings__casts_numeric_to_float32(dtype: type[np.generic]) -> None:
    """A float64 or int32 array is safely cast to float32."""
    sample_ids = [uuid4()]
    embeddings = np.array([[1, 2, 3]], dtype=dtype)

    result = embedding_validation.validate_and_coerce_embeddings(
        sample_ids=sample_ids, embeddings=embeddings
    )

    assert result.dtype == np.float32
    np.testing.assert_allclose(result, embeddings, rtol=1e-6)


def test_validate_and_coerce_embeddings__rejects_non_numeric_dtype() -> None:
    embeddings = np.full((1, _EMBEDDING_DIMENSION), "s")

    with pytest.raises(ValueError, match=r"must be numeric"):
        embedding_validation.validate_and_coerce_embeddings(
            sample_ids=[uuid4()], embeddings=embeddings
        )


@pytest.mark.parametrize("invalid_value", [np.nan, np.inf, 1e308])
def test_validate_and_coerce_embeddings__rejects_non_finite_values(invalid_value: float) -> None:
    """Non-finite values before or after float32 coercion are rejected."""
    sample_ids = [uuid4()]
    embeddings = np.zeros((1, _EMBEDDING_DIMENSION), dtype=np.float64)
    embeddings[0, 0] = invalid_value

    with pytest.raises(ValueError, match=r"NaN or infinite"):
        embedding_validation.validate_and_coerce_embeddings(
            sample_ids=sample_ids, embeddings=embeddings
        )


@pytest.mark.parametrize(
    "embeddings",
    [
        np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -2.0]], dtype=np.float32),
        np.zeros((0, 0), dtype=np.float32),
    ],
)
def test_check_no_zero_vectors(embeddings: np.ndarray) -> None:
    embedding_validation.check_no_zero_vectors(embeddings=embeddings)


def test_check_no_zero_vectors__rejects_zero_vectors() -> None:
    embeddings = np.array([[1.0, 0.0], [0.0, 0.0], [2.0, 2.0], [0.0, 0.0]], dtype=np.float32)

    with pytest.raises(
        ValueError, match=r"must not be zero vectors, got 2\. The first is in row 1\.$"
    ):
        embedding_validation.check_no_zero_vectors(embeddings=embeddings)


def test_check_no_zero_vectors__rejects_norm_that_rounds_to_zero() -> None:
    embeddings = np.array([[1e-30, 0.0]], dtype=np.float32)

    with pytest.raises(ValueError, match=r"must not be zero vectors"):
        embedding_validation.check_no_zero_vectors(embeddings=embeddings)
