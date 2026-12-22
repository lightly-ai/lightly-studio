"""The tables that hold the values of each kind of object that writes name."""

from __future__ import annotations

from collections.abc import Mapping

from sqlmodel import SQLModel

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.object_detection import ObjectDetectionAnnotationTable
from lightly_studio.models.annotation.polygon import PolygonAnnotationTable
from lightly_studio.models.annotation.segmentation import SegmentationAnnotationTable
from lightly_studio.models.caption import CaptionTable
from lightly_studio.models.temporal_span import TemporalSpanTable
from lightly_studio.write_recorder.entity_type import EntityType

ENTITY_TABLES: Mapping[EntityType, tuple[type[SQLModel], ...]] = {
    EntityType.ANNOTATION: (
        AnnotationBaseTable,
        ObjectDetectionAnnotationTable,
        PolygonAnnotationTable,
        SegmentationAnnotationTable,
        TemporalSpanTable,
    ),
    EntityType.CAPTION: (CaptionTable, TemporalSpanTable),
}
"""The tables that hold the values of an object, by the type of the object.

In each table, the primary key `sample_id` is the ID of the object that owns the row. An object
has at most one row in each table. The first table holds the base row of the object.

The list has no table for cuboids yet. The writes name the cuboids that a user changes or deletes
(see `EntityType.ANNOTATION`), but a reader of these tables does not get their geometry.

These tables also do not hold the annotation class, the object track, the tags and the source of
an annotation. No `EntityType` names these objects, for example when a user deletes a class.
"""
