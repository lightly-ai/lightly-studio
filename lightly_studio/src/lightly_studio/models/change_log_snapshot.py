"""The full state of one annotation in a change log entry.

A snapshot extends the create model of its entity. `from_table` fills each field by name, and a
test fails when the create model gets a field that `from_table` does not know. Stored snapshots
are never migrated. Increase `schema_version` only for a rename or a change of meaning, and
upgrade the old version where snapshots are read.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import JsonValue

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationCreate
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate


class AnnotationSnapshot(AnnotationCreate):
    """The full state of one annotation. It holds enough data to restore the annotation.

    Tags and metadata of the annotation are not in the snapshot.

    Attributes:
        schema_version: The version of this snapshot format.
        sample_id: The ID of the annotation.
        collection_id: The annotation collection of the annotation.
        created_at: When the annotation was created. Lists sort annotations by it.
    """

    schema_version: Literal[1] = 1
    sample_id: UUID
    collection_id: UUID
    created_at: datetime

    @classmethod
    def from_table(cls, annotation: AnnotationBaseTable, collection_id: UUID) -> AnnotationSnapshot:
        """Builds the snapshot from an annotation and its details rows."""
        return cls(
            sample_id=annotation.sample_id,
            collection_id=collection_id,
            created_at=annotation.created_at,
            annotation_label_id=annotation.annotation_label_id,
            annotation_type=annotation.annotation_type,
            confidence=annotation.confidence,
            parent_sample_id=annotation.parent_sample_id,
            object_track_id=annotation.object_track_id,
            **_get_details_fields(annotation=annotation),
        )

    def to_json(self) -> dict[str, JsonValue]:
        """Returns the snapshot as JSON, without the fields that are None."""
        return self.model_dump(mode="json", exclude_none=True)


def _get_details_fields(annotation: AnnotationBaseTable) -> dict[str, Any]:
    """Returns the fields of the details rows of the annotation."""
    fields: dict[str, Any] = {}
    box = (
        annotation.object_detection_details
        or annotation.segmentation_details
        or annotation.polygon_details
    )
    if box is not None:
        fields.update(x=box.x, y=box.y, width=box.width, height=box.height)
    if annotation.segmentation_details is not None:
        fields["segmentation_mask"] = annotation.segmentation_details.segmentation_mask
    if annotation.polygon_details is not None:
        fields["polygons"] = annotation.polygon_details.polygons
    if annotation.cuboid_3d_details is not None:
        fields["cuboid_3d"] = Cuboid3DCreate.model_validate(
            annotation.cuboid_3d_details.model_dump()
        )
    span = annotation.temporal_span_details
    if span is not None:
        fields.update(start_time_s=span.start_time_s, end_time_s=span.end_time_s)
    return fields
