"""Request and response models of the v1 annotation routes."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationView
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST

MAX_ANNOTATIONS_PER_REQUEST = 1000


class AnnotationCreateRequest(BaseModel):
    """Request body to add annotations to samples of one collection.

    Attributes:
        annotations: The annotations to add.
        collection_name: The name of the annotation collection. None uses the default.
        covered_sample_ids: Parent samples that the annotation collection covers, also
            samples without annotations.
    """

    model_config = ConfigDict(extra="forbid")

    annotations: list[AnnotationCreate] = Field(max_length=MAX_ANNOTATIONS_PER_REQUEST)
    collection_name: str | None = None
    covered_sample_ids: list[UUID] = Field(
        default_factory=list, max_length=MAX_SAMPLE_IDS_PER_REQUEST
    )


class AnnotationCreateResponse(BaseModel):
    """Response body with the IDs of the new annotations, in the order of the request."""

    annotation_ids: list[UUID]


class AnnotationDeleteRequest(BaseModel):
    """Request body to delete annotations by ID."""

    model_config = ConfigDict(extra="forbid")

    annotation_ids: list[UUID] = Field(min_length=1, max_length=MAX_ANNOTATIONS_PER_REQUEST)


class AnnotationBatchGetRequest(BaseModel):
    """Request body to get the annotations of samples.

    Attributes:
        parent_sample_ids: The samples to get the annotations of.
        annotation_source_id: The annotation source to get the annotations of. None gets the
            annotations of all annotation sources.
    """

    model_config = ConfigDict(extra="forbid")

    parent_sample_ids: list[UUID] = Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)
    annotation_source_id: UUID | None = None


class AnnotationBatchGetResponse(BaseModel):
    """Response body with the annotations of the samples.

    Attributes:
        annotations: The annotations of all requested samples.
    """

    annotations: list[AnnotationView]


class AnnotationBoundingBoxUpdateRequest(BaseModel):
    """Request body to replace the bounding box of an annotation, in pixels."""

    model_config = ConfigDict(extra="forbid")

    x: int
    y: int
    width: int
    height: int


class AnnotationSegmentationMaskUpdateRequest(BaseModel):
    """Request body to replace the segmentation mask of an annotation."""

    model_config = ConfigDict(extra="forbid")

    segmentation_mask: list[int]


class AnnotationPolygonsUpdateRequest(BaseModel):
    """Request body to replace the polygons of an annotation."""

    model_config = ConfigDict(extra="forbid")

    polygons: Polygons


class AnnotationSourceDeleteResponse(BaseModel):
    """Response body with the number of annotations that the delete removed."""

    deleted_annotation_count: int
