"""Get the parent sample IDs of annotations and of the other annotations of their tracks."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import or_
from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_parent_sample_ids_with_object_tracks(
    session: Session, annotation_ids: Collection[UUID]
) -> set[UUID]:
    """Get the parent sample IDs of annotations and of all annotations in their object tracks.

    Args:
        session: The database session.
        annotation_ids: The IDs of the annotations. IDs that do not exist are ignored.

    Returns:
        The IDs of the samples that the annotations belong to, and of the samples that the
        annotations of their object tracks belong to.
    """
    parent_sample_ids: set[UUID] = set()
    for batch in batching.batched(items=set(annotation_ids)):
        object_track_ids = select(AnnotationBaseTable.object_track_id).where(
            col(AnnotationBaseTable.sample_id).in_(batch),
            col(AnnotationBaseTable.object_track_id).is_not(None),
        )
        parent_sample_ids.update(
            session.exec(
                select(AnnotationBaseTable.parent_sample_id)
                .where(
                    or_(
                        col(AnnotationBaseTable.sample_id).in_(batch),
                        col(AnnotationBaseTable.object_track_id).in_(object_track_ids),
                    )
                )
                .distinct()
            ).all()
        )
    return parent_sample_ids
