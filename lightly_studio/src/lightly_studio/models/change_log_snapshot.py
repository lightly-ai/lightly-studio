"""The full state of one entity in a change log record.

A snapshot extends the create model of its entity, so a new field with a default goes into
the history with no change here. Stored snapshots are never migrated. Increase
`schema_version` only for a rename or a change of meaning, and upgrade the old version where
snapshots are read.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal
from uuid import UUID

from sqlmodel import Field

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationCreate
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.caption import CaptionCreate, CaptionTable


class AnnotationSnapshot(AnnotationCreate):
    """The full state of one annotation. It holds enough data to restore the annotation.

    Attributes:
        schema_version: The version of this snapshot format.
        sample_id: The id of the annotation.
        collection_id: The annotation collection of the annotation.
        tag_ids: The tags of the annotation.
    """

    schema_version: Literal[1] = 1
    sample_id: UUID
    collection_id: UUID
    tag_ids: list[UUID] = Field(default_factory=list)

    @classmethod
    def from_table(
        cls, annotation: AnnotationBaseTable, collection_id: UUID, tag_ids: Sequence[UUID]
    ) -> AnnotationSnapshot:
        """Builds the snapshot of an annotation and the details row of its type."""
        return cls(
            sample_id=annotation.sample_id,
            collection_id=collection_id,
            tag_ids=list(tag_ids),
            annotation_label_id=annotation.annotation_label_id,
            annotation_type=annotation.annotation_type,
            confidence=annotation.confidence,
            parent_sample_id=annotation.parent_sample_id,
            object_track_id=annotation.object_track_id,
            **_details_fields(annotation=annotation),
        )

    def to_json(self) -> dict[str, Any]:
        """Returns the snapshot as JSON, without the fields that are None."""
        return self.model_dump(mode="json", exclude_none=True)


class CaptionSnapshot(CaptionCreate):
    """The full state of one caption. It holds enough data to restore the caption.

    Attributes:
        schema_version: The version of this snapshot format.
        sample_id: The id of the caption.
        collection_id: The caption collection of the caption.
    """

    schema_version: Literal[1] = 1
    sample_id: UUID
    collection_id: UUID

    @classmethod
    def from_table(cls, caption: CaptionTable, collection_id: UUID) -> CaptionSnapshot:
        """Builds the snapshot of a caption and its optional temporal span."""
        span = caption.temporal_span_details
        return cls(
            sample_id=caption.sample_id,
            collection_id=collection_id,
            parent_sample_id=caption.parent_sample_id,
            text=caption.text,
            start_time_s=span.start_time_s if span else None,
            end_time_s=span.end_time_s if span else None,
        )

    def to_json(self) -> dict[str, Any]:
        """Returns the snapshot as JSON, without the fields that are None."""
        return self.model_dump(mode="json", exclude_none=True)


def _details_fields(annotation: AnnotationBaseTable) -> dict[str, Any]:
    """Returns the geometry fields of the details row that the annotation type uses."""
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
