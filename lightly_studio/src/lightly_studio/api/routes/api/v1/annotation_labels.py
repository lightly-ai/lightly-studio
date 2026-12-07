"""v1 route to get annotation classes by name and to create the missing classes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.annotation_label import (
    AnnotationLabelGetOrCreateRequest,
    AnnotationLabelGetOrCreateResponse,
    AnnotationLabelView,
)
from lightly_studio.models.dataset import DatasetTable
from lightly_studio.resolvers import annotation_label_resolver

annotation_labels_router = APIRouter()


@annotation_labels_router.post(
    "/datasets/{dataset_id}/annotation_labels:getOrCreate",
    response_model=AnnotationLabelGetOrCreateResponse,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_LABEL_WRITE))],
)
def v1_get_or_create_annotation_labels(
    session: SessionDep, dataset_id: UUID, request: AnnotationLabelGetOrCreateRequest
) -> AnnotationLabelGetOrCreateResponse:
    """Get annotation classes of a dataset by name. Create the classes that do not exist."""
    if session.get(DatasetTable, dataset_id) is None:
        raise NotFoundError(f"Dataset with ID {dataset_id} not found.")
    labels = annotation_label_resolver.get_or_create_by_names(
        session=session, dataset_id=dataset_id, label_names=request.label_names
    )
    return AnnotationLabelGetOrCreateResponse(
        labels=[AnnotationLabelView.model_validate(label) for label in labels]
    )
