"""Create annotation route."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from fastapi.params import Body
from pydantic import BaseModel

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import AnnotationListenerDep
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.annotation.annotation_base import (
    AnnotationType,
    AnnotationView,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.models.attribute import AttributeValueCreate
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service.create_annotation import AnnotationCreateParams

create_annotation_router = APIRouter()


class AnnotationCreateInput(BaseModel):
    """API interface to create annotation.

    If annotation_collection_name is None, a default name is set.

    Attributes:
        attribute_values: The attribute values to set on the new annotation, at most one for each
            attribute.
    """

    annotation_label_id: UUID
    annotation_type: AnnotationType
    annotation_collection_name: str | None = None
    parent_sample_id: UUID
    object_track_id: UUID | None = None
    create_new_track: bool = False
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None
    segmentation_mask: list[int] | None = None
    polygons: Polygons | None = None
    start_time_s: float | None = None
    end_time_s: float | None = None
    cuboid_3d: Cuboid3DCreate | None = None
    attribute_values: list[AttributeValueCreate] = []


@create_annotation_router.post(
    "/annotations",
    response_model=AnnotationView,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def create_annotation(
    collection_id: Annotated[
        UUID, Path(title="collection Id", description="The ID of the collection")
    ],
    session: SessionDep,
    create_annotation_input: Annotated[AnnotationCreateInput, Body()],
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> AnnotationView:
    """Create a new annotation."""
    write_guard.check_samples(
        action=Action.ANNOTATION_WRITE, sample_ids=[create_annotation_input.parent_sample_id]
    )
    annotation = annotations_service.create_annotation(
        session=session,
        annotation=AnnotationCreateParams(
            collection_id=collection_id, **create_annotation_input.model_dump()
        ),
    )
    annotation_listener.notify_annotations_with_object_tracks(
        listener=listener, session=session, annotation_ids=[annotation.sample_id]
    )
    return AnnotationView.from_annotation_table(annotation=annotation)
