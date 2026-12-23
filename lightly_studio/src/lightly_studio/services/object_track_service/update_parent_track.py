"""Update the parent track of an object track."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def update_parent_track(
    session: Session,
    dataset_id: UUID,
    object_track_id: UUID,
    parent_object_track_id: UUID | None,
) -> ObjectTrackTable | None:
    """Set or remove the parent track, as one write block.

    The update replaces the track and its descendants with new tracks, so the annotations of all
    these tracks change.

    Args:
        session: Database session for executing the operation.
        dataset_id: The ID of the dataset that the track must belong to.
        object_track_id: The ID of the track to update.
        parent_object_track_id: The ID of the new parent track, or None to remove the parent.

    Returns:
        The new track, or the same track if it already has this parent. None if the dataset has
        no track with this ID.

    Raises:
        ValueError: If the parent track is missing or in another dataset, or if the update would
            create a cycle.
    """
    # A recorder reads and locks the annotations that the block names, so return before the block
    # if the update changes nothing.
    track = object_track_resolver.get_by_id(session=session, object_track_id=object_track_id)
    if track is None or track.dataset_id != dataset_id:
        return None
    if track.parent_object_track_id == parent_object_track_id:
        # The resolver writes nothing here, but it checks the parent.
        return object_track_resolver.update_parent_track(
            session=session,
            dataset_id=dataset_id,
            object_track_id=object_track_id,
            parent_object_track_id=parent_object_track_id,
        )
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_UPDATE_TRACK
    ) as writes:
        writes.will_change(
            entity_type=EntityType.ANNOTATION,
            entity_ids=lambda: _get_annotation_ids_of_subtree(
                session=session, object_track_id=object_track_id
            ),
        )
        return object_track_resolver.update_parent_track(
            session=session,
            dataset_id=dataset_id,
            object_track_id=object_track_id,
            parent_object_track_id=parent_object_track_id,
        )


def _get_annotation_ids_of_subtree(session: Session, object_track_id: UUID) -> list[UUID]:
    """Return the IDs of the annotations on the track and on its descendants."""
    descendant_ids = object_track_resolver.get_descendant_ids(
        session=session, object_track_id=object_track_id
    )
    return annotation_resolver.get_ids_by_object_track_ids(
        session=session, object_track_ids=[object_track_id, *descendant_ids]
    )
