"""The kind of write block of annotation updates."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from lightly_studio.write_recorder.action_type import ActionType

if TYPE_CHECKING:
    from lightly_studio.services.annotations_service.update_annotation import AnnotationUpdate


def get_action_type(annotation_updates: Sequence[AnnotationUpdate]) -> ActionType:
    """Returns the kind of the one field that the updates change, or the general update kind."""
    action_types = {
        action_type
        for annotation_update in annotation_updates
        for action_type in _get_action_types(annotation_update=annotation_update)
    }
    return action_types.pop() if len(action_types) == 1 else ActionType.ANNOTATION_UPDATE


def _get_action_types(annotation_update: AnnotationUpdate) -> set[ActionType]:
    action_types: set[ActionType] = set()
    if annotation_update.label_name is not None:
        action_types.add(ActionType.ANNOTATION_UPDATE_CLASS)
    geometry = (
        annotation_update.bounding_box,
        annotation_update.segmentation_mask,
        annotation_update.polygons,
        annotation_update.cuboid_3d,
    )
    if any(field is not None for field in geometry):
        action_types.add(ActionType.ANNOTATION_UPDATE_GEOMETRY)
    if annotation_update.start_time_s is not None or annotation_update.end_time_s is not None:
        action_types.add(ActionType.ANNOTATION_UPDATE_TEMPORAL_SPAN)
    if annotation_update.update_object_track:
        action_types.add(ActionType.ANNOTATION_UPDATE_TRACK)
    return action_types
