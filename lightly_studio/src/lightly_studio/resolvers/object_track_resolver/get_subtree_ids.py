"""Get the IDs of an object track and its descendants."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.object_track import ObjectTrackTable


def get_subtree_ids(session: Session, object_track_id: UUID) -> list[UUID]:
    """Get the IDs of an object track, its child tracks and their descendants, in no order.

    Args:
        session: Database session for executing the operation.
        object_track_id: The ID of the track at the top.

    Returns:
        The IDs of the tracks. Empty if the track does not exist.
    """
    subtree = (
        select(col(ObjectTrackTable.object_track_id).label("object_track_id"))
        .where(col(ObjectTrackTable.object_track_id) == object_track_id)
        .cte(name="subtree", recursive=True)
    )
    subtree = subtree.union(
        select(ObjectTrackTable.object_track_id).join(
            subtree, col(ObjectTrackTable.parent_object_track_id) == subtree.c.object_track_id
        )
    )
    return list(session.exec(select(subtree.c.object_track_id)).all())
