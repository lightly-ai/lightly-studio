"""General annotation update service."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.change_log import recorder
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
)
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service.update_annotation import AnnotationUpdate

_UPDATE = "annotation.update"
_UPDATE_GEOMETRY = "annotation.update_geometry"
_UPDATE_TEMPORAL_SPAN = "annotation.update_temporal_span"
_ACTION_TYPE_OF_FIELD = {
    "label_name": "annotation.update_label",
    "bounding_box": _UPDATE_GEOMETRY,
    "segmentation_mask": _UPDATE_GEOMETRY,
    "polygons": _UPDATE_GEOMETRY,
    "cuboid_3d": _UPDATE_GEOMETRY,
    "start_time_s": _UPDATE_TEMPORAL_SPAN,
    "end_time_s": _UPDATE_TEMPORAL_SPAN,
}


def update_annotations(
    session: Session, annotation_updates: list[AnnotationUpdate]
) -> list[AnnotationBaseTable]:
    """Update multiple annotations.

    If an annotation is part of an object track, this function updates the label for all
    annotations in the same object track. This is done to ensure that the label is
    consistent across all annotations in the track. If multiple updates for annotations
    in the same track are provided, the last update in the list determines the final label
    for all annotations in that track.

    Args:
        session: Database session for executing the operation.
        annotation_updates: List of objects containing updates for the annotations.

    The updates are one action of the change log, and the function commits them.

    Returns:
        List of updated annotations.
    """
    with recorder.record_annotation_changes(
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


def _get_action_type(annotation_updates: list[AnnotationUpdate]) -> str:
    action_types = {
        action_type
        for annotation_update in annotation_updates
        for field_name, action_type in _ACTION_TYPE_OF_FIELD.items()
        if getattr(annotation_update, field_name) is not None
    }
    return action_types.pop() if len(action_types) == 1 else _UPDATE


def _get_changed_annotation_ids(
    session: Session, annotation_updates: list[AnnotationUpdate]
) -> list[UUID]:
    # A new label goes to all annotations of the track, see `update_annotations`.
    relabeled_ids = [
        annotation_update.annotation_id
        for annotation_update in annotation_updates
        if annotation_update.label_name is not None
    ]
    ids_in_same_tracks = annotation_resolver.get_ids_in_same_tracks(
        session=session, annotation_ids=relabeled_ids
    )
    updated_ids = [annotation_update.annotation_id for annotation_update in annotation_updates]
    return list(dict.fromkeys([*updated_ids, *ids_in_same_tracks]))
