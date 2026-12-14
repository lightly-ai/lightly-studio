"""Get the IDs of the annotations in object tracks."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_ids_by_object_track_ids(session: Session, object_track_ids: Collection[UUID]) -> set[UUID]:
    """Returns the IDs of all annotations in the given object tracks."""
    annotation_ids: set[UUID] = set()
    for batch in batching.batched(items=object_track_ids):
        annotation_ids.update(
            session.exec(
                select(AnnotationBaseTable.sample_id).where(
                    col(AnnotationBaseTable.object_track_id).in_(batch)
                )
            ).all()
        )
    return annotation_ids
