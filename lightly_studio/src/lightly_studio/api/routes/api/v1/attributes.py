"""v1 routes to get and to add the attributes that the annotations of a dataset can have."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.v1 import datasets
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeAddRequest,
    AttributeListResponse,
)
from lightly_studio.resolvers import attribute_resolver
from lightly_studio.services import attribute_service

attributes_router = APIRouter()


@attributes_router.get("/datasets/{dataset_id}/attributes", response_model=AttributeListResponse)
def v1_read_attributes(session: SessionDep, dataset_id: UUID) -> AttributeListResponse:
    """Get the attributes of a dataset with their options in display order."""
    datasets.validate_dataset_exists(session=session, dataset_id=dataset_id)
    return AttributeListResponse(
        attributes=attribute_resolver.get_all_by_dataset_id(session=session, dataset_id=dataset_id)
    )


@attributes_router.post(
    "/datasets/{dataset_id}/attributes:add",
    response_model=AddedAttributes,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_LABEL_WRITE))],
)
def v1_add_attributes(
    session: SessionDep, dataset_id: UUID, request: AttributeAddRequest
) -> AddedAttributes:
    """Add the attributes that a dataset does not have, and the options that it misses.

    A definition that is not valid gives status 400, and nothing is added.
    """
    datasets.validate_dataset_exists(session=session, dataset_id=dataset_id)
    return attribute_service.add_attributes(
        session=session, dataset_id=dataset_id, definitions=request.definitions
    )
