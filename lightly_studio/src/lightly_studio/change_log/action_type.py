"""The kinds of action on annotations that writes report to the change log."""

from __future__ import annotations

from enum import Enum


class AnnotationAction(str, Enum):
    """The kind of an action on annotations.

    A deployment that keeps a change log stores the value, so do not rename one.

    Attributes:
        CREATE: Creates an annotation.
        UPDATE: Changes more than one kind of field, for example the class and the box.
        UPDATE_CLASS: Changes the annotation class.
        UPDATE_GEOMETRY: Changes the box, the mask, the polygons or the cuboid.
        UPDATE_TEMPORAL_SPAN: Changes the start and end time.
        UPDATE_TRACK: Moves annotations to another object track, or out of one.
        DELETE: Deletes an annotation.
    """

    CREATE = "annotation.create"
    UPDATE = "annotation.update"
    UPDATE_CLASS = "annotation.update_class"
    UPDATE_GEOMETRY = "annotation.update_geometry"
    UPDATE_TEMPORAL_SPAN = "annotation.update_temporal_span"
    UPDATE_TRACK = "annotation.update_track"
    DELETE = "annotation.delete"
