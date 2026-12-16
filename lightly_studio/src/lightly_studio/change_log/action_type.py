"""The kinds of action that writes report to the change log."""

from __future__ import annotations

from enum import Enum


class ActionType(str, Enum):
    """The kind of an action of a user.

    A deployment that keeps a change log stores the value, so do not rename one.

    Attributes:
        ANNOTATION_CREATE: Creates annotations.
        ANNOTATION_UPDATE: Changes more than one kind of field, for example the class and the box.
        ANNOTATION_UPDATE_CLASS: Changes the annotation class.
        ANNOTATION_UPDATE_GEOMETRY: Changes the box, the mask, the polygons or the cuboid.
        ANNOTATION_UPDATE_TEMPORAL_SPAN: Changes the start and end time.
        ANNOTATION_UPDATE_TRACK: Moves annotations to another object track, or out of one.
        ANNOTATION_DELETE: Deletes annotations.
    """

    ANNOTATION_CREATE = "annotation.create"
    ANNOTATION_UPDATE = "annotation.update"
    ANNOTATION_UPDATE_CLASS = "annotation.update_class"
    ANNOTATION_UPDATE_GEOMETRY = "annotation.update_geometry"
    ANNOTATION_UPDATE_TEMPORAL_SPAN = "annotation.update_temporal_span"
    ANNOTATION_UPDATE_TRACK = "annotation.update_track"
    ANNOTATION_DELETE = "annotation.delete"
