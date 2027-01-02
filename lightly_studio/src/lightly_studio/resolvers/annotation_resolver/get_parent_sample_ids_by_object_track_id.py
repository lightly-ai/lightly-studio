"""Get the parent sample IDs of the annotations of an object track."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sequence import SampleSequenceLinkTable


def get_parent_sample_ids_by_object_track_id(
    session: Session,
    object_track_id: UUID,
    annotation_collection_id: UUID | None = None,
    sequence_id: UUID | None = None,
) -> set[UUID]:
    """Get the parent sample IDs of the annotations of an object track.

    Args:
        session: The database session.
        object_track_id: The ID of the object track.
        annotation_collection_id: If set, only use the annotations of this annotation
            collection.
        sequence_id: If set, only use the annotations whose parent samples are in this
            sequence.

    Returns:
        The IDs of the samples that the annotations of the track belong to.
    """
    query = (
        select(AnnotationBaseTable.parent_sample_id)
        .where(col(AnnotationBaseTable.object_track_id) == object_track_id)
        .distinct()
    )
    if annotation_collection_id is not None:
        query = query.join(
            SampleTable, col(SampleTable.sample_id) == col(AnnotationBaseTable.sample_id)
        ).where(col(SampleTable.collection_id) == annotation_collection_id)
    if sequence_id is not None:
        query = query.join(
            SampleSequenceLinkTable,
            col(SampleSequenceLinkTable.sample_id) == col(AnnotationBaseTable.parent_sample_id),
        ).where(col(SampleSequenceLinkTable.sequence_sample_id) == sequence_id)
    return set(session.exec(query).all())
