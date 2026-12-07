"""Request and response models of the v1 annotation routes."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

from lightly_studio.models.annotation.annotation_base import AnnotationCreate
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

    annotation_ids: list[UUID] = Field(min_length=1, max_length=MAX_ANNOTATIONS_PER_REQUEST)
