"""Query for video samples lacking an embedding."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_embedding import SampleEmbeddingTable
from lightly_studio.models.video import VideoTable


def get_unembedded_sample_ids(
    session: Session,
    collection_id: UUID,
    embedding_model_id: UUID | None,
) -> list[UUID]:
    """Return IDs of video samples in the collection that have no embedding of the model.

    Args:
        session: Database session for resolver operations.
        collection_id: The video collection to scan.
        embedding_model_id: Model whose existing embeddings mark a video as done. If None, the
            collection has no model yet, so all its videos are returned.

    Returns:
        Video sample IDs that still need an embedding, ordered by video path.
    """
    query = (
        select(col(VideoTable.sample_id))
        .join(SampleTable, col(SampleTable.sample_id) == col(VideoTable.sample_id))
        .where(col(SampleTable.collection_id) == collection_id)
        .order_by(col(VideoTable.file_path_abs))
    )
    if embedding_model_id is not None:
        has_embedding = (
            select(col(SampleEmbeddingTable.sample_id))
            .where(
                col(SampleEmbeddingTable.sample_id) == col(VideoTable.sample_id),
                col(SampleEmbeddingTable.embedding_model_id) == embedding_model_id,
            )
            .exists()
        )
        query = query.where(~has_embedding)
    return list(session.exec(query).all())
