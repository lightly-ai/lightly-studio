"""Route to move annotations to a different annotation source."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from fastapi.params import Body
from pydantic import BaseModel, Field

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.collection import get_and_validate_collection_id
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.collection import CollectionTable
from lightly_studio.services import annotations_service

move_annotations_to_source_router = APIRouter()


class MoveAnnotationsToSourceInput(BaseModel):
    """API input to move annotations to a different annotation source."""

    annotation_ids: list[UUID] = Field(min_length=1)
    target_annotation_collection_id: UUID


class MoveAnnotationsToSourceResult(BaseModel):
    """Result of a move of annotations to a different annotation source."""

    annotation_ids: list[UUID]
    """The IDs of the moved annotations in the target source, in the order of the input."""


@move_annotations_to_source_router.post(
    "/annotations/move_to_source",
    response_model=MoveAnnotationsToSourceResult,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def move_annotations_to_source(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: Annotated[MoveAnnotationsToSourceInput, Body()],
) -> MoveAnnotationsToSourceResult:
    """Move annotations to a different annotation source of the collection.

    The moved annotations get new IDs and have no confidence.
    """
    return MoveAnnotationsToSourceResult(
        annotation_ids=annotations_service.move_annotations_to_source(
            session=session,
            collection_id=collection.collection_id,
            annotation_ids=body.annotation_ids,
            target_annotation_collection_id=body.target_annotation_collection_id,
        )
    )
