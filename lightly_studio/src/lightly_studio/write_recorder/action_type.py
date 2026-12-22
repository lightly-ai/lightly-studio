"""The kinds of write block that writes name."""

from __future__ import annotations

from enum import Enum


class ActionType(str, Enum):
    """The kind of a write block.

    A recorder can store the value, so do not rename one.

    Attributes:
        ANNOTATION_CREATE: Creates annotations.
        ANNOTATION_UPDATE: Changes more than one kind of field, for example the class and the box.
        ANNOTATION_UPDATE_CLASS: Changes the annotation class.
        ANNOTATION_UPDATE_GEOMETRY: Changes the box, the mask, the polygons or the cuboid.
        ANNOTATION_UPDATE_TEMPORAL_SPAN: Changes the start and end time.
        ANNOTATION_UPDATE_TRACK: Moves annotations to another object track, or out of one. Also
            changes the parent of an object track.
        ANNOTATION_UPDATE_TRACK_EXTENT: Changes the first and last tick of an object track in a
            sequence. Creates, changes and deletes cuboids of the track.
        ANNOTATION_DELETE: Deletes annotations.
        ANNOTATION_DELETE_CLASS: Deletes an annotation class with its annotations.
        ANNOTATION_DELETE_SOURCE: Deletes an annotation source with its annotations.
        ANNOTATION_CLASSIFY: Replaces the annotations of a classifier with its new predictions.
        CAPTION_CREATE: Creates captions.
        CAPTION_UPDATE: Changes the text or the temporal span of a caption.
        CAPTION_DELETE: Deletes captions.
    """

    ANNOTATION_CREATE = "annotation.create"
    ANNOTATION_UPDATE = "annotation.update"
    ANNOTATION_UPDATE_CLASS = "annotation.update_class"
    ANNOTATION_UPDATE_GEOMETRY = "annotation.update_geometry"
    ANNOTATION_UPDATE_TEMPORAL_SPAN = "annotation.update_temporal_span"
    ANNOTATION_UPDATE_TRACK = "annotation.update_track"
    ANNOTATION_UPDATE_TRACK_EXTENT = "annotation.update_track_extent"
    ANNOTATION_DELETE = "annotation.delete"
    ANNOTATION_DELETE_CLASS = "annotation.delete_class"
    ANNOTATION_DELETE_SOURCE = "annotation.delete_source"
    ANNOTATION_CLASSIFY = "annotation.classify"
    CAPTION_CREATE = "caption.create"
    CAPTION_UPDATE = "caption.update"
    CAPTION_DELETE = "caption.delete"
