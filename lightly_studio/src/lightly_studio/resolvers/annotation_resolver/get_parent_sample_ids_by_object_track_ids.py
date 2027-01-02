"""Get the parent sample IDs of the annotations of object tracks."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_parent_sample_ids_by_object_track_ids(
    session: Session, object_track_ids: Collection[UUID]
) -> set[UUID]:
    """Get the parent sample IDs of the annotations of object tracks.

    Args:
        session: The database session.
        object_track_ids: The IDs of the object tracks. IDs that do not exist are ignored.

    Returns:
        The IDs of the samples that the annotations of the tracks belong to.
    """
    parent_sample_ids: set[UUID] = set()
    for batch in batching.batched(items=set(object_track_ids)):
        parent_sample_ids.update(
            session.exec(
                select(AnnotationBaseTable.parent_sample_id)
                .where(col(AnnotationBaseTable.object_track_id).in_(batch))
                .distinct()
            ).all()
        )
    return parent_sample_ids
