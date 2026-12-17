"""Handler for database operations related to embedding models."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.embedding_model import (
    EmbeddingModelCreate,
    EmbeddingModelTable,
)


def create(
    session: Session, embedding_model: EmbeddingModelCreate, commit: bool = True
) -> EmbeddingModelTable:
    """Create a new EmbeddingModel in the database.

    Pass ``commit=False`` to create it as part of a larger transaction that the caller commits.
    """
    db_embedding_model = EmbeddingModelTable.model_validate(embedding_model)
    session.add(db_embedding_model)
    session.flush()
    if commit:
        session.commit()
    session.refresh(db_embedding_model)
    return db_embedding_model


def get_or_create(
    session: Session, embedding_model: EmbeddingModelCreate, commit: bool = True
) -> EmbeddingModelTable:
    """Retrieve an existing EmbeddingModel by name or create a new one if it does not exist.

    Pass ``commit=False`` to create it as part of a larger transaction that the caller commits.
    """
    db_model = get_by_name(
        session=session,
        dataset_id=embedding_model.dataset_id,
        name=embedding_model.name,
    )
    if db_model is None:
        return create(session=session, embedding_model=embedding_model, commit=commit)

    if db_model.embedding_dimension != embedding_model.embedding_dimension:
        raise ValueError(
            f"Embedding model '{embedding_model.name}' has dimension "
            f"{db_model.embedding_dimension}, not {embedding_model.embedding_dimension}."
        )
    return db_model


def set_api_key(
    session: Session, embedding_model_id: UUID, api_key: str | None
) -> EmbeddingModelTable:
    """Set the API key of an embedding model, replacing any key already stored.

    Args:
        session: The database session.
        embedding_model_id: The embedding model to update.
        api_key: The bearer token for the remote embedding backend, or None to clear it.

    Returns:
        The updated embedding model.

    Raises:
        ValueError: If no embedding model with the given ID exists.
    """
    db_embedding_model = get_by_id(session=session, embedding_model_id=embedding_model_id)
    if db_embedding_model is None:
        raise ValueError(f"Embedding model with id {embedding_model_id} not found.")

    db_embedding_model.api_key = api_key
    session.add(db_embedding_model)
    session.commit()
    session.refresh(db_embedding_model)
    return db_embedding_model


def set_remote_embedder(
    session: Session, embedding_model_id: UUID, url: str, api_key: str | None
) -> EmbeddingModelTable:
    """Point an embedding model at a remote embedding backend.

    Args:
        session: The database session.
        embedding_model_id: The embedding model to update.
        url: The base URL of the remote embedding backend.
        api_key: The bearer token for the backend, or None if it needs none.

    Returns:
        The updated embedding model.

    Raises:
        ValueError: If no embedding model with the given ID exists.
    """
    db_embedding_model = get_by_id(session=session, embedding_model_id=embedding_model_id)
    if db_embedding_model is None:
        raise ValueError(f"Embedding model with id {embedding_model_id} not found.")

    db_embedding_model.remote_embedder_url = url
    db_embedding_model.api_key = api_key
    session.add(db_embedding_model)
    session.commit()
    session.refresh(db_embedding_model)
    return db_embedding_model


def get_by_id(session: Session, embedding_model_id: UUID) -> EmbeddingModelTable | None:
    """Retrieve a single embedding model by ID."""
    return session.exec(
        select(EmbeddingModelTable).where(
            EmbeddingModelTable.embedding_model_id == embedding_model_id
        )
    ).one_or_none()


def get_by_name(session: Session, dataset_id: UUID, name: str) -> EmbeddingModelTable | None:
    """Retrieve a single embedding model by name within a dataset.

    Args:
        session: The database session.
        dataset_id: The dataset in which to search for the embedding model.
        name: The name identifying the embedding model.

    Returns:
        The matching embedding model, or None if no matching model exists.
    """
    query = (
        select(EmbeddingModelTable)
        .where(EmbeddingModelTable.name == name)
        .where(EmbeddingModelTable.dataset_id == dataset_id)
    )
    return session.exec(query).one_or_none()


def get_all_by_dataset_id(session: Session, dataset_id: UUID) -> list[EmbeddingModelTable]:
    """Retrieve all embedding models of a dataset, ordered by name."""
    query = (
        select(EmbeddingModelTable)
        .where(EmbeddingModelTable.dataset_id == dataset_id)
        .order_by(col(EmbeddingModelTable.name))
    )
    return list(session.exec(query).all())
