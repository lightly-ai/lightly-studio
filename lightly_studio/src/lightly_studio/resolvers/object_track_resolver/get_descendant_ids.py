"""Get the IDs of the descendant tracks of an object track."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.object_track import ObjectTrackTable


def get_descendant_ids(session: Session, object_track_id: UUID) -> set[UUID]:
    """Get the IDs of the child tracks of a track, of their child tracks, and so on.

    Args:
        session: Database session.
        object_track_id: ID of the track.

    Returns:
        The IDs of all descendant tracks. The ID of the track itself is not included.
    """
    descendant_ids: set[UUID] = set()
    parent_ids = {object_track_id}
    while parent_ids:
        child_ids = set(
            session.exec(
                select(ObjectTrackTable.object_track_id).where(
                    col(ObjectTrackTable.parent_object_track_id).in_(parent_ids)
                )
            ).all()
        )
        parent_ids = child_ids - descendant_ids
        descendant_ids.update(parent_ids)
    return descendant_ids
