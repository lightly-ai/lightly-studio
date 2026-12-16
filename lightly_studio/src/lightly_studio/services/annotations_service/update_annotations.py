"""General annotation update service."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.change_log import changes
from lightly_studio.change_log.action_type import ActionType
from lightly_studio.change_log.entity_type import EntityType
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
)
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service.update_annotation import AnnotationUpdate


def update_annotations(
    session: Session, annotation_updates: list[AnnotationUpdate]
) -> list[AnnotationBaseTable]:
    """Update multiple annotations.

    If an annotation is part of an object track, this function updates the label for all
    annotations in the same object track. This is done to ensure that the label is
    consistent across all annotations in the track. If multiple updates for annotations
    in the same track are provided, the last update in the list determines the final label
    for all annotations in that track.

    The updates are one action of the change log, and the function commits them. The action does
    not name the interpolated cuboids that a cuboid or track update creates or replaces.

    Args:
        session: Database session for executing the operation.
        annotation_updates: List of objects containing updates for the annotations.

    Returns:
        List of updated annotations.

    Raises:
        RuntimeError: If no entry point set the action context of the change log.
    """
    if not annotation_updates:
        return []
    annotation_ids = [annotation_update.annotation_id for annotation_update in annotation_updates]
    with changes.record_action(
        session=session, action_type=_get_action_type(annotation_updates=annotation_updates)
    ) as action:
        action.will_change(entity_type=EntityType.ANNOTATION, entity_ids=annotation_ids)
        label_id_by_track_id = _update_annotations(
            session=session, annotation_updates=annotation_updates
        )
        for track_id, label_id in label_id_by_track_id.items():
            action.will_change(
                entity_type=EntityType.ANNOTATION,
                entity_ids=annotation_resolver.get_ids_by_object_track_ids(
                    session=session, object_track_ids=[track_id]
                ),
            )
            annotation_resolver.update_label_by_object_track_id(
                session=session, object_track_id=track_id, annotation_label_id=label_id
            )
    # The commit expires the updated annotations, so load them again in one query.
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


def _get_action_type(annotation_updates: Sequence[AnnotationUpdate]) -> ActionType:
    actions = {
        action
        for annotation_update in annotation_updates
        for action in _get_actions(annotation_update=annotation_update)
    }
    return actions.pop() if len(actions) == 1 else ActionType.ANNOTATION_UPDATE


def _get_actions(annotation_update: AnnotationUpdate) -> set[ActionType]:
    actions: set[ActionType] = set()
    if annotation_update.label_name is not None:
        actions.add(ActionType.ANNOTATION_UPDATE_CLASS)
    geometry = (
        annotation_update.bounding_box,
        annotation_update.segmentation_mask,
        annotation_update.polygons,
        annotation_update.cuboid_3d,
    )
    if any(field is not None for field in geometry):
        actions.add(ActionType.ANNOTATION_UPDATE_GEOMETRY)
    if annotation_update.start_time_s is not None or annotation_update.end_time_s is not None:
        actions.add(ActionType.ANNOTATION_UPDATE_TEMPORAL_SPAN)
    if annotation_update.update_object_track:
        actions.add(ActionType.ANNOTATION_UPDATE_TRACK)
    return actions
