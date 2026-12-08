"""This module defines the base annotation model."""

from abc import ABC
from collections.abc import Mapping
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic import Field as PydanticField
from sqlalchemy.orm import Mapped
from sqlmodel import Field, Index, Relationship, SQLModel

from lightly_studio.core.video import frame_decoding
from lightly_studio.models.annotation.cuboid_3d import (
    Cuboid3DAnnotationTable,
    Cuboid3DAnnotationView,
    Cuboid3DCreate,
)
from lightly_studio.models.annotation.lines_3d import (
    Lines3DAnnotationTable,
    Lines3DAnnotationView,
    Lines3DCreate,
)
from lightly_studio.models.annotation.object_detection import (
    ObjectDetectionAnnotationTable,
    ObjectDetectionAnnotationView,
)
from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.models.annotation.polygon import (
    PolygonAnnotationTable,
    PolygonAnnotationView,
    Polygons,
)
from lightly_studio.models.annotation.segmentation import (
    SegmentationAnnotationTable,
    SegmentationAnnotationView,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.temporal_span import TemporalSpanTable, TemporalSpanView
from lightly_studio.models.video import VideoFrameTable

if TYPE_CHECKING:
    from lightly_studio.models.annotation_label import (
        AnnotationLabelTable,
    )
    from lightly_studio.models.image import ImageTable
    from lightly_studio.models.tag import TagTable

else:
    TagTable = object
    AnnotationLabelTable = object
    ImageTable = object


class AnnotationType(str, Enum):
    """The type of annotations."""

    CLASSIFICATION = "classification"
    SEGMENTATION_MASK = "segmentation_mask"
    OBJECT_DETECTION = "object_detection"
    CUBOID_3D = "cuboid_3d"
    POLYGON = "polygon"
    LINES_3D = "lines_3d"


# Annotation types that have a bounding box and can be cropped for embedding.
CROPPABLE_ANNOTATION_TYPES = [
    AnnotationType.OBJECT_DETECTION,
    AnnotationType.SEGMENTATION_MASK,
    AnnotationType.POLYGON,
]


class AnnotationBaseTable(SQLModel, table=True):
    """Base class for all annotation models."""

    __tablename__ = "annotation_base"
    # Composite index on the adjacency sort keys that live on the annotation itself. The
    # keyset seek walks the parent media in path order and looks up each parent's
    # annotations here, already ordered by the remaining tiebreakers. See LIG-10067.
    __table_args__ = (
        Index(
            "ix_annotation_base_parent_sample_id_created_at_sample_id",
            "parent_sample_id",
            "created_at",
            "sample_id",
        ),
    )

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)

    sample_id: UUID = Field(foreign_key="sample.sample_id", primary_key=True)
    annotation_type: AnnotationType
    annotation_label_id: UUID = Field(
        foreign_key="annotation_label.annotation_label_id", index=True
    )

    confidence: float | None = None
    parent_sample_id: UUID = Field(foreign_key="sample.sample_id", index=True)

    object_track_id: UUID | None = Field(
        default=None, foreign_key="object_track.object_track_id", index=True
    )

    annotation_label: Mapped["AnnotationLabelTable"] = Relationship(
        sa_relationship_kwargs={"lazy": "select"},
    )
    sample: Mapped["SampleTable"] = Relationship(
        sa_relationship_kwargs={
            "lazy": "select",
            "foreign_keys": "[AnnotationBaseTable.sample_id]",
        },
    )
    parent_sample: Mapped[Optional["SampleTable"]] = Relationship(
        back_populates="annotations",
        sa_relationship_kwargs={
            "lazy": "select",
            "foreign_keys": "[AnnotationBaseTable.parent_sample_id]",
        },
    )

    # Details about object detection.
    object_detection_details: Mapped[Optional["ObjectDetectionAnnotationTable"]] = Relationship(
        back_populates="annotation_base",
        sa_relationship_kwargs={"lazy": "select"},
    )

    # Details about 3D cuboids.
    cuboid_3d_details: Mapped[Optional["Cuboid3DAnnotationTable"]] = Relationship(
        back_populates="annotation_base",
        sa_relationship_kwargs={"lazy": "select"},
    )

    # Details about 3D lines.
    lines_3d_details: Mapped[Optional["Lines3DAnnotationTable"]] = Relationship(
        back_populates="annotation_base",
        sa_relationship_kwargs={"lazy": "select"},
    )

    # Details about segmentation.
    segmentation_details: Mapped[Optional["SegmentationAnnotationTable"]] = Relationship(
        back_populates="annotation_base",
        sa_relationship_kwargs={"lazy": "select"},
    )

    # Details about polygons.
    polygon_details: Mapped[Optional["PolygonAnnotationTable"]] = Relationship(
        back_populates="annotation_base",
        sa_relationship_kwargs={"lazy": "select"},
    )

    # Optional temporal bounds for this annotation's sample.
    temporal_span_details: Mapped[Optional["TemporalSpanTable"]] = Relationship(
        sa_relationship_kwargs={
            "primaryjoin": "AnnotationBaseTable.sample_id == foreign(TemporalSpanTable.sample_id)",
            "lazy": "selectin",
            "uselist": False,
            "viewonly": True,
        },
    )

    # The track this annotation belongs to, if any.
    object_track: Mapped[Optional["ObjectTrackTable"]] = Relationship(
        sa_relationship_kwargs={"lazy": "joined"},
    )

    @property
    def annotation_collection_id(self) -> UUID:
        """Return the collection ID of the annotation sample."""
        return self.sample.collection_id


class AnnotationCreate(ABC, SQLModel):
    """Input model for creating annotations."""

    # Required properties for all annotations.
    annotation_label_id: UUID
    annotation_type: AnnotationType
    confidence: float | None = None
    parent_sample_id: UUID

    # Optional tracking association.
    object_track_id: UUID | None = None

    # Optional properties for object detection.
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None

    # Optional properties for segmentation.
    segmentation_mask: list[int] | None = None

    # Optional properties for polygons.
    polygons: Polygons | None = None

    # Optional properties for temporal annotations.
    start_time_s: float | None = None
    end_time_s: float | None = None

    # Optional properties for cuboid_3d.
    cuboid_3d: Cuboid3DCreate | None = None

    # Optional properties for lines_3d.
    lines_3d: Lines3DCreate | None = None


class AnnotationView(BaseModel):
    """Response model for bounding box annotation."""

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)

    class AnnotationLabel(SQLModel):
        """Model used when retrieving an annotation label."""

        annotation_label_name: str

    class AnnotationViewTag(SQLModel):
        """Tag view inside Annotation view."""

        tag_id: UUID
        name: str

    parent_sample_id: UUID
    sample_id: UUID
    annotation_collection_id: UUID
    annotation_type: AnnotationType
    annotation_label: AnnotationLabel
    confidence: float | None = None
    order_value: float | None = None
    created_at: datetime

    object_detection_details: ObjectDetectionAnnotationView | None = None
    cuboid_3d_details: Cuboid3DAnnotationView | None = None
    lines_3d_details: Lines3DAnnotationView | None = None
    segmentation_details: SegmentationAnnotationView | None = None
    polygon_details: PolygonAnnotationView | None = None
    temporal_span_details: TemporalSpanView | None = None
    object_track_id: UUID | None = None
    object_track_number: int | None = None
    parent_object_track_number: int | None = None
    parent_object_track_class_name: str | None = None
    """Only populated for tick-details responses. ``None`` elsewhere."""

    tags: list[AnnotationViewTag] = []

    @classmethod
    def from_annotation_table(
        cls,
        annotation: "AnnotationBaseTable",
        order_value: float | None = None,
        parent_track_class_names: Mapping[UUID, str] | None = None,
    ) -> "AnnotationView":
        """Convert an AnnotationBaseTable to an AnnotationView.

        Args:
            annotation: The annotation row to convert.
            order_value: Primary sort value for the current grid sort, when provided by the
                resolver. Mutually exclusive with the payload view's ``similarity_score``
                for the grid overlay.
            parent_track_class_names: Pre-fetched mapping from parent object track ID to
                class name. When omitted, the parent class name is not populated.
        """
        parent_track_id = (
            annotation.object_track.parent_object_track_id if annotation.object_track else None
        )
        parent_track_class_name = None
        if parent_track_class_names is not None and parent_track_id is not None:
            parent_track_class_name = parent_track_class_names.get(parent_track_id)

        annotation_type = annotation.annotation_type
        return cls(
            parent_sample_id=annotation.parent_sample_id,
            sample_id=annotation.sample_id,
            annotation_collection_id=annotation.sample.collection_id,
            annotation_type=annotation_type,
            confidence=annotation.confidence,
            order_value=order_value,
            created_at=annotation.created_at,
            object_track_id=annotation.object_track_id,
            object_track_number=annotation.object_track.object_track_number
            if annotation.object_track
            else None,
            parent_object_track_number=annotation.object_track.parent_object_track.object_track_number
            if annotation.object_track and annotation.object_track.parent_object_track
            else None,
            parent_object_track_class_name=parent_track_class_name,
            temporal_span_details=TemporalSpanView(
                start_time_s=annotation.temporal_span_details.start_time_s,
                end_time_s=annotation.temporal_span_details.end_time_s,
            )
            if annotation.temporal_span_details
            else None,
            annotation_label=cls.AnnotationLabel(
                annotation_label_name=annotation.annotation_label.annotation_label_name
            ),
            # Check the type first. Each read of unloaded details runs a lazy SELECT.
            object_detection_details=ObjectDetectionAnnotationView(
                x=annotation.object_detection_details.x,
                y=annotation.object_detection_details.y,
                width=annotation.object_detection_details.width,
                height=annotation.object_detection_details.height,
            )
            if annotation_type == AnnotationType.OBJECT_DETECTION
            and annotation.object_detection_details
            else None,
            cuboid_3d_details=Cuboid3DAnnotationView(
                frame_id=annotation.cuboid_3d_details.frame_id,
                px=annotation.cuboid_3d_details.px,
                py=annotation.cuboid_3d_details.py,
                pz=annotation.cuboid_3d_details.pz,
                qx=annotation.cuboid_3d_details.qx,
                qy=annotation.cuboid_3d_details.qy,
                qz=annotation.cuboid_3d_details.qz,
                qw=annotation.cuboid_3d_details.qw,
                sx=annotation.cuboid_3d_details.sx,
                sy=annotation.cuboid_3d_details.sy,
                sz=annotation.cuboid_3d_details.sz,
                interpolated=annotation.cuboid_3d_details.interpolated,
            )
            if annotation_type == AnnotationType.CUBOID_3D and annotation.cuboid_3d_details
            else None,
            segmentation_details=SegmentationAnnotationView(
                width=annotation.segmentation_details.width,
                height=annotation.segmentation_details.height,
                x=annotation.segmentation_details.x,
                y=annotation.segmentation_details.y,
                segmentation_mask=annotation.segmentation_details.segmentation_mask,
            )
            if annotation_type == AnnotationType.SEGMENTATION_MASK
            and annotation.segmentation_details
            else None,
            polygon_details=PolygonAnnotationView.model_validate(annotation.polygon_details)
            if annotation_type == AnnotationType.POLYGON and annotation.polygon_details
            else None,
            lines_3d_details=Lines3DAnnotationView.model_validate(annotation.lines_3d_details)
            if annotation_type == AnnotationType.LINES_3D and annotation.lines_3d_details
            else None,
            tags=[
                cls.AnnotationViewTag(tag_id=t.tag_id, name=t.name) for t in annotation.sample.tags
            ],
        )


class AnnotationViewsWithCount(BaseModel):
    """Response model for counted annotations."""

    model_config = ConfigDict(populate_by_name=True)

    annotations: list[AnnotationView] = PydanticField(..., alias="data")
    total_count: int
    next_cursor: int | None = PydanticField(..., alias="nextCursor")


class SampleAnnotationView(BaseModel):
    """Response model for sample annotation view."""

    model_config = ConfigDict(populate_by_name=True)

    collection_id: UUID


class ImageAnnotationView(BaseModel):
    """Response model for image annotation view."""

    model_config = ConfigDict(populate_by_name=True)

    sample_id: UUID
    file_path_abs: str
    width: int
    height: int
    sample: SampleAnnotationView


class VideoAnnotationView(BaseModel):
    """Response model for video view."""

    height: int
    width: int
    file_path_abs: str


class VideoFrameAnnotationView(BaseModel):
    """Response model for video frame annotation view."""

    model_config = ConfigDict(populate_by_name=True)

    sample_id: UUID
    width: int
    """Width of the frame in display orientation, in pixels."""
    height: int
    """Height of the frame in display orientation, in pixels."""
    video: VideoAnnotationView


class AnnotationWithPayloadView(BaseModel):
    """Response model for annotation with payload."""

    model_config = ConfigDict(populate_by_name=True)

    parent_sample_type: SampleType
    annotation: AnnotationView
    parent_sample_data: ImageAnnotationView | VideoFrameAnnotationView
    # Set when results are ordered by embedding similarity search.
    similarity_score: float | None = None


class AnnotationWithPayloadAndCountView(BaseModel):
    """Response model for counted annotations with payload."""

    model_config = ConfigDict(populate_by_name=True)

    annotations: list[AnnotationWithPayloadView] = PydanticField(..., alias="data")
    total_count: int
    next_cursor: int | None = PydanticField(None, alias="nextCursor")


class SampleAnnotationDetailsView(BaseModel):
    """Response model for sample annotation details view."""

    sample_id: UUID
    collection_id: UUID
    tags: list["TagTable"] = []

    @classmethod
    def from_sample_table(cls, sample: SampleTable) -> "SampleAnnotationDetailsView":
        """Convert sample table to sample annotation details view."""
        return SampleAnnotationDetailsView(
            sample_id=sample.sample_id,
            tags=sample.tags,
            collection_id=sample.collection_id,
        )


class ImageAnnotationDetailsView(BaseModel):
    """Response model for image annotation details view."""

    model_config = ConfigDict(populate_by_name=True)

    file_path_abs: str
    file_name: str
    width: int
    height: int
    sample: SampleAnnotationDetailsView

    @classmethod
    def from_image_table(cls, image: ImageTable) -> "ImageAnnotationDetailsView":
        """Convert image table to image annotation details view."""
        return ImageAnnotationDetailsView(
            height=image.height,
            width=image.width,
            file_path_abs=image.file_path_abs,
            file_name=image.file_name,
            sample=SampleAnnotationDetailsView.from_sample_table(image.sample),
        )


class VideoFrameAnnotationDetailsView(BaseModel):
    """Response model for video frame annotation view."""

    model_config = ConfigDict(populate_by_name=True)

    sample_id: UUID
    frame_number: int
    frame_timestamp_s: float
    width: int
    """Width of the frame in display orientation, in pixels."""
    height: int
    """Height of the frame in display orientation, in pixels."""

    video: VideoAnnotationView
    sample: SampleAnnotationDetailsView

    @classmethod
    def from_video_frame_table(
        cls, video_frame: VideoFrameTable
    ) -> "VideoFrameAnnotationDetailsView":
        """Convert video frame table to video frame annotation details view."""
        width, height = frame_decoding.get_display_size(
            width=video_frame.video.width,
            height=video_frame.video.height,
            rotation_deg=video_frame.rotation_deg,
        )
        return VideoFrameAnnotationDetailsView(
            sample_id=video_frame.sample_id,
            frame_number=video_frame.frame_number,
            frame_timestamp_s=video_frame.frame_timestamp_s,
            width=width,
            height=height,
            video=VideoAnnotationView(
                width=video_frame.video.width,
                height=video_frame.video.height,
                file_path_abs=video_frame.video.file_path_abs,
            ),
            sample=SampleAnnotationDetailsView.from_sample_table(video_frame.sample),
        )


class AnnotationDetailsWithPayloadView(BaseModel):
    """Response model for annotation details with payload."""

    model_config = ConfigDict(populate_by_name=True)

    parent_sample_type: SampleType
    annotation: AnnotationView
    parent_sample_data: ImageAnnotationDetailsView | VideoFrameAnnotationDetailsView
