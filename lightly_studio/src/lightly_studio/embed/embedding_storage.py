"""Validation and persistence for sample embeddings."""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from typing import Any
from uuid import UUID

import numpy as np
from numpy.typing import NDArray
from sqlmodel import Session
from tqdm import tqdm

from lightly_studio.database import db_manager
from lightly_studio.embed import embedder_registry, embedding_validation
from lightly_studio.errors import EmbeddingModelNotFoundError, NotFoundError
from lightly_studio.models.embedding_model import EmbeddingModelCreate, EmbeddingModelTable
from lightly_studio.models.sample_embedding import SampleEmbeddingCreate
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    collection_resolver,
    embedding_model_resolver,
    sample_embedding_resolver,
    sample_resolver,
)
from lightly_studio.utils import batching

logger = logging.getLogger(__name__)

# Number of embeddings inserted per database round-trip. Larger batches mean fewer
# round-trips but higher peak memory. 1024 balances the two.
EMBEDDING_INSERTION_BATCH_SIZE = 1024
_MAX_SAMPLE_IDS_IN_ERROR = 5
# Number of embeddings read per database round-trip. It limits the memory of a streamed read.
EMBEDDING_READ_BATCH_SIZE = 1024


def store_embeddings(
    session: Session,
    model_id: UUID,
    sample_ids: Sequence[UUID],
    embeddings: NDArray[np.float32],
    show_progress: bool = True,
) -> None:
    """Store embeddings in the database.

    Insertion is batched to reduce peak memory. All batches of one call are committed
    together. A caller that embeds in chunks calls this once per chunk, so a failure
    keeps the chunks stored before it.

    Raises:
        ValueError: If the embeddings fail validation. See
            `embedding_validation.validate_and_coerce_embeddings`.
    """
    embeddings = embedding_validation.validate_and_coerce_embeddings(
        sample_ids=sample_ids, embeddings=embeddings
    )
    _check_dimension(session=session, model_id=model_id, embeddings=embeddings)

    with tqdm(
        total=len(sample_ids),
        desc="Storing embeddings",
        unit=" embeddings",
        disable=not show_progress,
    ) as progress:
        for batch in batching.batched(
            items=zip(sample_ids, embeddings), batch_size=EMBEDDING_INSERTION_BATCH_SIZE
        ):
            sample_embeddings = [
                SampleEmbeddingCreate(
                    sample_id=sample_id,
                    embedding_model_id=model_id,
                    embedding=embedding,
                )
                for sample_id, embedding in batch
            ]
            sample_embedding_resolver.create_many(
                session=session, sample_embeddings=sample_embeddings, commit=False
            )

            progress.update(len(sample_embeddings))

    session.commit()


def add_embeddings(
    session: Session,
    collection_id: UUID,
    embedding_model_name: str,
    sample_ids: Sequence[UUID],
    embeddings: NDArray[np.number[Any]],
) -> None:
    """Store embeddings that were computed outside of LightlyStudio.

    Gets or creates the embedding model with the name in the dataset of the collection and links
    it to the collection. The default embedding model of the collection does not change. A
    sample that already has an embedding of the model keeps it, and a warning gives the number
    of these samples. An empty list of sample IDs stores nothing. If the call fails, it stores
    no embedding, model or link.

    N is the number of samples and D is the dimension of the embeddings.

    Args:
        session: The database session.
        collection_id: The collection that contains the samples.
        embedding_model_name: The name of the embedding model. It must not be the name of a
            model that an embedder computes, for example a built-in model.
        sample_ids: The N samples, one for each row of `embeddings`.
        embeddings: The embeddings of shape (N, D) of a numeric dtype.

    Raises:
        NotFoundError: If the collection does not exist.
        ValueError: If the embeddings fail validation, an embedding is a zero vector, a sample
            ID is not unique, a sample does not exist or is not in the collection, an embedder
            computes the embedding model, or the embedding model exists with a different
            dimension.
    """
    embeddings_float32 = embedding_validation.validate_and_coerce_embeddings(
        sample_ids=sample_ids, embeddings=embeddings
    )
    embedding_validation.check_no_zero_vectors(embeddings=embeddings_float32)
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise NotFoundError(f"Collection with ID {collection_id} not found.")
    if len(sample_ids) == 0:
        return
    _check_samples_in_collection(
        session=session, collection_id=collection_id, sample_ids=sample_ids
    )
    try:
        embedding_model_id = _get_or_add_embedding_model(
            session=session,
            dataset_id=collection.dataset_id,
            collection_id=collection_id,
            name=embedding_model_name,
            embedding_dimension=embeddings_float32.shape[1],
        )
        _warn_about_kept_embeddings(
            session=session,
            embedding_model_id=embedding_model_id,
            embedding_model_name=embedding_model_name,
            sample_ids=sample_ids,
        )
        store_embeddings(
            session=session,
            model_id=embedding_model_id,
            sample_ids=sample_ids,
            embeddings=embeddings_float32,
            show_progress=False,
        )
    except Exception:
        session.rollback()
        raise


def get_embedding_model(
    session: Session, collection_id: UUID, embedding_model_name: str | None
) -> EmbeddingModelTable:
    """Get an embedding model of a collection by name. None gets the default model.

    Raises:
        EmbeddingModelNotFoundError: If the collection has no such embedding model.
    """
    embedding_model_id = collection_embedding_model_resolver.get_model_id_by_name(
        session=session, collection_id=collection_id, embedding_model_name=embedding_model_name
    )
    embedding_model = embedding_model_resolver.get_by_id(
        session=session, embedding_model_id=embedding_model_id
    )
    if embedding_model is None:
        raise EmbeddingModelNotFoundError(f"Embedding model {embedding_model_id} not found.")
    return embedding_model


def get_embeddings(
    session: Session,
    collection_id: UUID,
    embedding_model_name: str | None,
    sample_ids: Sequence[UUID],
) -> tuple[list[UUID], NDArray[np.float32]]:
    """Get the embeddings of samples, in the order of `sample_ids`.

    N is the number of samples with an embedding of the model and D is the dimension of the
    model. A sample without an embedding of the model is left out. If no sample has one, the
    shape is (0, D). The collection selects the model. The function does not check that the
    samples are in the collection.

    Returns:
        The N sample IDs and their embeddings, a float32 array of shape (N, D).

    Raises:
        EmbeddingModelNotFoundError: If the collection has no such embedding model.
        ValueError: If a stored embedding does not have the dimension of the model.
    """
    embedding_model = get_embedding_model(
        session=session, collection_id=collection_id, embedding_model_name=embedding_model_name
    )
    rows = sample_embedding_resolver.get_by_sample_ids(
        session=session,
        sample_ids=list(sample_ids),
        embedding_model_id=embedding_model.embedding_model_id,
    )
    if any(len(row.embedding) != embedding_model.embedding_dimension for row in rows):
        raise ValueError(
            f"A stored embedding of the embedding model '{embedding_model.name}' does not have "
            f"the dimension {embedding_model.embedding_dimension} of the model."
        )
    embeddings = np.array([row.embedding for row in rows], dtype=np.float32)
    return (
        [row.sample_id for row in rows],
        embeddings.reshape(len(rows), embedding_model.embedding_dimension),
    )


def iter_embeddings(
    embedding_model_id: UUID,
    embedding_model_name: str,
    embedding_dimension: int,
    sample_ids: Sequence[UUID],
) -> Iterator[tuple[list[UUID], NDArray[np.float32]]]:
    """Read the embeddings of samples from the database in batches, in the order of `sample_ids`.

    Each batch reads in its own short session, closed before the batch is yielded, so a slow
    consumer holds no database connection.

    Each batch has N sample IDs and their embeddings of shape (N, D), D is
    `embedding_dimension`. A batch is never empty. A sample without an embedding of the model is
    left out.

    Raises:
        ValueError: If a stored embedding does not have the dimension of the model.
    """
    for batch in batching.batched(items=sample_ids, batch_size=EMBEDDING_READ_BATCH_SIZE):
        with db_manager.session() as session:
            rows = sample_embedding_resolver.get_by_sample_ids(
                session=session, sample_ids=batch, embedding_model_id=embedding_model_id
            )
        if not rows:
            continue
        if any(len(row.embedding) != embedding_dimension for row in rows):
            raise ValueError(
                f"A stored embedding of the embedding model '{embedding_model_name}' does not "
                f"have the dimension {embedding_dimension} of the model."
            )
        yield (
            [row.sample_id for row in rows],
            np.array([row.embedding for row in rows], dtype=np.float32),
        )


def _check_dimension(session: Session, model_id: UUID, embeddings: NDArray[np.float32]) -> None:
    """Make sure that the embeddings have the dimension of the embedding model.

    Raises:
        ValueError: If the embedding model does not exist or has a different dimension.
    """
    if embeddings.shape[0] == 0:
        return
    embedding_model = embedding_model_resolver.get_by_id(
        session=session, embedding_model_id=model_id
    )
    if embedding_model is None:
        raise ValueError(f"No embedding model found with ID {model_id}")

    actual_dimension = embeddings.shape[1]
    if actual_dimension != embedding_model.embedding_dimension:
        raise ValueError(
            f"Embedding dimension ({actual_dimension}) does not match the embedding "
            f"model's declared dimension ({embedding_model.embedding_dimension})."
        )


def _check_samples_in_collection(
    session: Session, collection_id: UUID, sample_ids: Sequence[UUID]
) -> None:
    """Make sure that each sample exists and is in the collection.

    Raises:
        ValueError: If a sample does not exist or is in a different collection.
    """
    samples = sample_resolver.get_many_by_id(session=session, sample_ids=list(sample_ids))
    found_ids = {sample.sample_id for sample in samples if sample.collection_id == collection_id}
    missing_ids = [str(sample_id) for sample_id in sample_ids if sample_id not in found_ids]
    if missing_ids:
        raise ValueError(
            f"Samples that do not exist or are not in collection {collection_id} "
            f"({len(missing_ids)}): {', '.join(missing_ids[:_MAX_SAMPLE_IDS_IN_ERROR])}."
        )


def _get_or_add_embedding_model(
    session: Session, dataset_id: UUID, collection_id: UUID, name: str, embedding_dimension: int
) -> UUID:
    """Get or create the embedding model in the dataset and link it to the collection.

    Does not commit. The caller commits or rolls back.

    Raises:
        ValueError: If an embedder computes the embedding model, or the embedding model exists
            with a different dimension.
    """
    embedding_model = embedding_model_resolver.get_or_create(
        session=session,
        embedding_model=EmbeddingModelCreate(
            name=name, embedding_dimension=embedding_dimension, dataset_id=dataset_id
        ),
        commit=False,
    )
    if _has_embedder(session=session, embedding_model=embedding_model):
        raise ValueError(
            f"An embedder computes the embeddings of the embedding model '{name}'. "
            "Use a different name."
        )
    collection_embedding_model_resolver.get_or_add_collection_model(
        session=session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        commit=False,
    )
    return embedding_model.embedding_model_id


def _has_embedder(session: Session, embedding_model: EmbeddingModelTable) -> bool:
    """Report whether an embedder computes the embeddings of the embedding model.

    Only an embedder makes a model the default of a collection. This also finds a model of a
    custom embedder that the current process did not register.
    """
    return (
        embedding_model.remote_embedder_url is not None
        or embedder_registry.get_registry().has_space(space_key=embedding_model.name)
        or collection_embedding_model_resolver.is_default_of_any_collection(
            session=session, embedding_model_id=embedding_model.embedding_model_id
        )
    )


def _warn_about_kept_embeddings(
    session: Session,
    embedding_model_id: UUID,
    embedding_model_name: str,
    sample_ids: Sequence[UUID],
) -> None:
    """Log a warning if samples already have an embedding of the model, which they keep."""
    kept_count = len(
        sample_embedding_resolver.get_embedded_sample_ids(
            session=session, sample_ids=sample_ids, embedding_model_id=embedding_model_id
        )
    )
    if kept_count > 0:
        logger.warning(
            "The embedding model '%s' already has an embedding for %d of the samples. These "
            "samples keep their embedding.",
            embedding_model_name,
            kept_count,
        )
