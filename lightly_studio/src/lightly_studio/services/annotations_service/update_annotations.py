"""General annotation update service."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
)
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service import annotation_update_action_type
from lightly_studio.services.annotations_service.update_annotation import AnnotationUpdate
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.entity_type import EntityType


def update_annotations(
    session: Session, annotation_updates: list[AnnotationUpdate]
) -> list[AnnotationBaseTable]:
    """Update multiple annotations.

    If an annotation is part of an object track, this function updates the label for all
    annotations in the same object track. This is done to ensure that the label is
    consistent across all annotations in the track. If multiple updates for annotations
    in the same track are provided, the last update in the list determines the final label
    for all annotations in that track.

    The updates are one write block, and the function commits them. The block does not name
    the interpolated cuboids that a cuboid or track update creates or replaces.

    Args:
        session: Database session for executing the operation.
        annotation_updates: List of objects containing updates for the annotations.

    Returns:
        List of updated annotations.

    Raises:
        ValueError: If an annotation does not exist. Then the function updates none.
    """
    if not annotation_updates:
        return []
    annotation_ids = [annotation_update.annotation_id for annotation_update in annotation_updates]
    # The resolvers commit each update, so check all annotations before the first update.
    existing = annotation_resolver.get_by_ids(session=session, annotation_ids=annotation_ids)
    missing_ids = set(annotation_ids) - {annotation.sample_id for annotation in existing}
    if missing_ids:
        raise ValueError(f"Annotations with IDs {sorted(map(str, missing_ids))} not found.")
    with recorder.record_writes(
        session=session,
        action_type=annotation_update_action_type.get_action_type(
            annotation_updates=annotation_updates
        ),
    ) as writes:
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=annotation_ids)
        label_id_by_track_id = _update_annotations(
            session=session, annotation_updates=annotation_updates
        )
        writes.will_change(
            entity_type=EntityType.ANNOTATION,
            entity_ids=lambda: annotation_resolver.get_ids_by_object_track_ids(
                session=session, object_track_ids=list(label_id_by_track_id)
            ),
        )
        for track_id, label_id in label_id_by_track_id.items():
            annotation_resolver.update_label_by_object_track_id(
                session=session, object_track_id=track_id, annotation_label_id=label_id
            )
    # The commit expires the updated annotations, so load them again.
    return list(annotation_resolver.get_by_ids(session=session, annotation_ids=annotation_ids))


def _update_annotations(
    session: Session, annotation_updates: Sequence[AnnotationUpdate]
) -> dict[UUID, UUID]:
    """Updates each annotation, and returns the new label of each track with a new label."""
    label_id_by_track_id: dict[UUID, UUID] = {}
    for annotation_update in annotation_updates:
        result = annotations_service.update_annotation(
            session=session, annotation_update=annotation_update
        )

        if annotation_update.label_name is not None and result.object_track_id is not None:
            # Overwriting the value reflects the last input update for that track
            label_id_by_track_id[result.object_track_id] = result.annotation_label_id
    return label_id_by_track_id
