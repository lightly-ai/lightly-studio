"""General annotation update service."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.change_log import changes
from lightly_studio.change_log.action_type import AnnotationAction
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
    not name the interpolated cuboids that a cuboid or track update creates.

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
    with changes.record_annotation_changes(
        session=session,
        action_type=_get_action_type(annotation_updates=annotation_updates),
        annotation_ids=_get_changed_annotation_ids(
            session=session, annotation_updates=annotation_updates
        ),
    ):
        _update_annotations(session=session, annotation_updates=annotation_updates)
    session.commit()
    # The commit expires the updated annotations, so load them again in one query.
    return list(
        annotation_resolver.get_by_ids(
            session=session,
            annotation_ids=[
                annotation_update.annotation_id for annotation_update in annotation_updates
            ],
        )
    )


def _update_annotations(session: Session, annotation_updates: list[AnnotationUpdate]) -> None:
    track_id_to_label_id: dict[UUID, UUID] = {}
    for annotation_update in annotation_updates:
        result = annotations_service.update_annotation(
            session,
            annotation_update,
        )

        if annotation_update.label_name is not None and result.object_track_id is not None:
            # Overwriting the value reflects the last input update for that track
            track_id_to_label_id[result.object_track_id] = result.annotation_label_id

    # Update the label for all annotations in the track if needed
    for object_track_id, annotation_label_id in track_id_to_label_id.items():
        annotation_resolver.update_label_by_object_track_id(
            session=session,
            object_track_id=object_track_id,
            annotation_label_id=annotation_label_id,
        )


def _get_action_type(annotation_updates: list[AnnotationUpdate]) -> AnnotationAction:
    actions = {
        action
        for annotation_update in annotation_updates
        for action in _get_actions(annotation_update=annotation_update)
    }
    return actions.pop() if len(actions) == 1 else AnnotationAction.UPDATE


def _get_actions(annotation_update: AnnotationUpdate) -> set[AnnotationAction]:
    actions: set[AnnotationAction] = set()
    if annotation_update.label_name is not None:
        actions.add(AnnotationAction.UPDATE_LABEL)
    geometry = (
        annotation_update.bounding_box,
        annotation_update.segmentation_mask,
        annotation_update.polygons,
        annotation_update.cuboid_3d,
    )
    if any(field is not None for field in geometry):
        actions.add(AnnotationAction.UPDATE_GEOMETRY)
    if annotation_update.start_time_s is not None or annotation_update.end_time_s is not None:
        actions.add(AnnotationAction.UPDATE_TEMPORAL_SPAN)
    if annotation_update.update_object_track:
        actions.add(AnnotationAction.UPDATE_TRACK)
    return actions


def _get_changed_annotation_ids(
    session: Session, annotation_updates: list[AnnotationUpdate]
) -> list[UUID]:
    updated_ids = list(
        dict.fromkeys(annotation_update.annotation_id for annotation_update in annotation_updates)
    )
    # A new label goes to all annotations of the track after the update, see
    # `update_annotations`. Another update of the list can move the annotation to that track.
    # The track before the update is included too, because the recorder gets the annotations
    # that the block may change.
    relabels = [
        annotation_update
        for annotation_update in annotation_updates
        if annotation_update.label_name is not None
    ]
    if not relabels:
        return updated_ids
    old_track_ids = {
        annotation.object_track_id
        for annotation in annotation_resolver.get_by_ids(
            session=session,
            annotation_ids=[annotation_update.annotation_id for annotation_update in relabels],
        )
        if annotation.object_track_id is not None
    }
    new_track_ids = {
        annotation_update.object_track_id
        for annotation_update in annotation_updates
        if annotation_update.update_object_track and annotation_update.object_track_id is not None
    }
    ids_in_tracks = annotation_resolver.get_ids_by_object_track_ids(
        session=session, object_track_ids=old_track_ids | new_track_ids
    )
    return list(dict.fromkeys([*updated_ids, *ids_in_tracks]))
