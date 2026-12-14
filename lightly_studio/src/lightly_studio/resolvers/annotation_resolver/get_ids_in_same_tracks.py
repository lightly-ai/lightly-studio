"""Get the annotations that share an object track with given annotations."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.utils import batching


def get_ids_in_same_tracks(session: Session, annotation_ids: Collection[UUID]) -> set[UUID]:
    """Returns the IDs of all annotations in the object tracks of the given annotations.

    The given annotations that are in a track are in the result too. Annotations without a
    track add nothing.
    """
    ids_in_same_tracks: set[UUID] = set()
    for batch in batching.batched(items=annotation_ids):
        track_ids = select(AnnotationBaseTable.object_track_id).where(
            col(AnnotationBaseTable.sample_id).in_(batch),
            col(AnnotationBaseTable.object_track_id).is_not(None),
        )
        ids_in_same_tracks.update(
            session.exec(
                select(AnnotationBaseTable.sample_id).where(
                    col(AnnotationBaseTable.object_track_id).in_(track_ids)
                )
            ).all()
        )
    return ids_in_same_tracks
