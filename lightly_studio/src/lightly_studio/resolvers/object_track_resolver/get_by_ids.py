"""Get object tracks by their IDs."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.object_track import ObjectTrackTable


def get_by_ids(session: Session, object_track_ids: Sequence[UUID]) -> list[ObjectTrackTable]:
    """Get the object tracks with the given IDs. Skip an ID that does not exist."""
    return list(
        session.exec(
            select(ObjectTrackTable).where(
                col(ObjectTrackTable.object_track_id).in_(object_track_ids)
            )
        ).all()
    )
