"""Get the IDs of the annotations in object tracks."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_ids_by_object_track_ids(session: Session, object_track_ids: Collection[UUID]) -> list[UUID]:
    """Get the IDs of all annotations in the given object tracks, in no order.

    Args:
        session: Database session.
        object_track_ids: The IDs of the object tracks.

    Returns:
        The IDs of the annotations. Empty if `object_track_ids` is empty.
    """
    annotation_ids: list[UUID] = []
    for batch in batching.batched(items=set(object_track_ids)):
        annotation_ids.extend(
            session.exec(
                select(AnnotationBaseTable.sample_id).where(
                    col(AnnotationBaseTable.object_track_id).in_(batch)
                )
            ).all()
        )
    return annotation_ids
