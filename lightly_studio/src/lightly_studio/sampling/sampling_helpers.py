"""Shared database helpers for sampling."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.database import db_insert
from lightly_studio.database.db_vector import Embedding
from lightly_studio.models.tag import TagTable
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    sample_embedding_resolver,
    tag_resolver,
)
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter


def get_embeddings_by_sample_ids(
    session: Session,
    collection_id: UUID,
    sample_ids: Sequence[UUID],
    embedding_model_name: str | None,
) -> list[Embedding]:
    """Resolve sample embeddings for the given model and sample ids.

    Output order matches ``sample_ids``.
    """
    embedding_model_id = collection_embedding_model_resolver.get_model_id_by_name(
        session=session,
        collection_id=collection_id,
        embedding_model_name=embedding_model_name,
    )
    embedding_tables = sample_embedding_resolver.get_by_sample_ids(
        session=session,
        sample_ids=list(sample_ids),
        embedding_model_id=embedding_model_id,
    )
    return [embedding.embedding for embedding in embedding_tables]


def get_sample_ids_with_embeddings(
    session: Session,
    collection_id: UUID,
    sample_ids: Iterable[UUID],
    embedding_model_names: Iterable[str | None],
) -> set[UUID]:
    """Return the IDs of the given samples that have an embedding of every given model.

    The model name ``None`` stands for the default embedding model of the collection.
    """
    embedded_sample_ids = set(sample_ids)
    for embedding_model_name in embedding_model_names:
        embedding_model_id = collection_embedding_model_resolver.get_model_id_by_name(
            session=session,
            collection_id=collection_id,
            embedding_model_name=embedding_model_name,
        )
        embedded_sample_ids = sample_embedding_resolver.get_embedded_sample_ids(
            session=session,
            sample_ids=embedded_sample_ids,
            embedding_model_id=embedding_model_id,
        )
    return embedded_sample_ids


def get_embeddings_by_tag_id(
    session: Session,
    collection_id: UUID,
    tag_id: UUID,
    embedding_model_name: str | None,
) -> list[Embedding]:
    """Resolve sample embeddings for the given model and sample tag."""
    embedding_model_id = collection_embedding_model_resolver.get_model_id_by_name(
        session=session,
        collection_id=collection_id,
        embedding_model_name=embedding_model_name,
    )
    embedding_tables = sample_embedding_resolver.get_all_by_collection_id(
        session=session,
        collection_id=collection_id,
        embedding_model_id=embedding_model_id,
        filters=SampleFilter(tag_ids=[tag_id]),
    )
    return [embedding.embedding for embedding in embedding_tables]


def create_result_tag(
    session: Session,
    collection_id: UUID,
    tag_name: str,
    selected_sample_ids: Sequence[UUID],
    existing_tag_id: UUID | None,
) -> None:
    """Assign to the validated preselection or create a new tag with an exclusive name."""
    tag_id = existing_tag_id
    if tag_id is None:
        tag = TagTable(name=tag_name, collection_id=collection_id)
        db_insert.insert_ignoring_conflicts(
            session=session, table=TagTable, rows=[tag.model_dump()]
        )
        tag_id = tag.tag_id
    assigned = tag_resolver.add_sample_ids_to_tag_id(
        session=session, tag_id=tag_id, sample_ids=list(selected_sample_ids)
    )
    if assigned is None:
        raise ValueError("The tag was removed or its name is already in use.")
