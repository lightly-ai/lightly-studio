"""Compute metadata as part of a sampling request."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlmodel import Session

from lightly_studio.metadata import compute_similarity, compute_typicality
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.resolvers import collection_embedding_model_resolver, tag_resolver
from lightly_studio.sampling.sampling_config import MetadataWeightingStrategy, Strategy


class TypicalityComputation(BaseModel):
    """Typicality metadata required before selection."""

    kind: Literal["typicality"]
    metadata_name: str = Field(min_length=1)


class SimilarityComputation(BaseModel):
    """Similarity metadata required before selection."""

    kind: Literal["similarity"]
    metadata_name: str = Field(min_length=1)
    query_tag_id: UUID


MetadataComputation = Annotated[
    TypicalityComputation | SimilarityComputation, Field(discriminator="kind")
]

# Every computation reads the default embedding model of the collection.
_COMPUTATION_EMBEDDING_MODEL_NAME: str | None = None


def compute_metadata(
    session: Session,
    collection: CollectionTable,
    computations: list[MetadataComputation],
) -> None:
    """Prepare metadata atomically using the collection's default embedding model.

    Roll back all metadata updates in the batch if any computation fails.
    Selection runs after this transaction and is not part of the rollback.
    """
    if not computations:
        return
    try:
        # Resolvers commit individually. Joining the outer transaction prevents those commits
        # from persisting a partial batch, without requiring savepoints unsupported by DuckDB.
        with Session(
            bind=session.connection(), join_transaction_mode="rollback_only"
        ) as batch_session:
            _compute_metadata(
                session=batch_session, collection=collection, computations=computations
            )
        session.commit()
    except Exception:
        session.rollback()
        raise


def get_similarity_query_tag_ids(
    computations: Sequence[MetadataComputation], strategies: Sequence[Strategy]
) -> list[UUID]:
    """Return reference tags for similarity scores used as selection weights."""
    weight_keys = {s.metadata_key for s in strategies if isinstance(s, MetadataWeightingStrategy)}
    return [
        computation.query_tag_id
        for computation in computations
        if isinstance(computation, SimilarityComputation)
        and computation.metadata_name in weight_keys
    ]


def get_embedding_model_names(computations: Sequence[MetadataComputation]) -> list[str | None]:
    """Return the names of the embedding models that the computations read.

    The name ``None`` stands for the default embedding model.
    """
    return [_COMPUTATION_EMBEDDING_MODEL_NAME] if computations else []


def _compute_metadata(
    session: Session,
    collection: CollectionTable,
    computations: list[MetadataComputation],
) -> None:
    """Compute the batch without committing individual metadata updates."""
    for computation in computations:
        if isinstance(computation, SimilarityComputation):
            if collection.sample_type not in {SampleType.IMAGE, SampleType.SEQUENCE}:
                raise ValueError("Similarity is only available for image and sequence collections.")
            tag = tag_resolver.get_by_id(session=session, tag_id=computation.query_tag_id)
            if tag is None or tag.collection_id != collection.collection_id:
                raise ValueError("Similarity query tag must belong to the sampling collection.")

        embedding_model_id = collection_embedding_model_resolver.get_model_id_by_name(
            session=session,
            collection_id=collection.collection_id,
            embedding_model_name=_COMPUTATION_EMBEDDING_MODEL_NAME,
        )
        if isinstance(computation, TypicalityComputation):
            compute_typicality.compute_typicality_metadata(
                session=session,
                collection_id=collection.collection_id,
                embedding_model_id=embedding_model_id,
                metadata_name=computation.metadata_name,
            )
        else:
            compute_similarity.compute_similarity_metadata(
                session=session,
                key_collection_id=collection.collection_id,
                embedding_model_id=embedding_model_id,
                query_tag_id=computation.query_tag_id,
                metadata_name=computation.metadata_name,
            )
