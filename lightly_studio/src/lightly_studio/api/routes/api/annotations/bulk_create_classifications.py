"""Bulk create classification annotation routes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from fastapi.params import Body
from pydantic import BaseModel
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import (
    AnnotationListener,
    AnnotationListenerDep,
)
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.collection import get_and_validate_collection_id
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED
from lightly_studio.database import db_array
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.collection import CollectionTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import annotation_resolver, grid_filter_sample_ids
from lightly_studio.resolvers.annotation_resolver.bulk_create_classifications import (
    BulkCreateClassificationsResult,
)
from lightly_studio.resolvers.grid_filter import GridFilter

bulk_create_classifications_router = APIRouter()


class BulkCreateClassificationsInput(BaseModel):
    """API input for bulk classification creation."""

    sample_ids: list[UUID]
    class_name: str
    annotation_collection_name: str | None = None


class BulkCreateClassificationsByFilterInput(BaseModel):
    """API input for filtered bulk classification creation."""

    filter: GridFilter
    class_name: str
    annotation_collection_name: str | None = None


@bulk_create_classifications_router.post(
    "/annotations/classifications/bulk_create",
    response_model=BulkCreateClassificationsResult,
    status_code=HTTP_STATUS_CREATED,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def bulk_create_classifications(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: Annotated[BulkCreateClassificationsInput, Body()],
    listener: AnnotationListenerDep,
) -> BulkCreateClassificationsResult:
    """Bulk-create classification annotations for selected samples."""
    result = annotation_resolver.bulk_create_classifications(
        session=session,
        parent_collection_id=collection.collection_id,
        parent_sample_ids_query=_build_sample_ids_query(
            collection_id=collection.collection_id,
            sample_ids=body.sample_ids,
        ),
        class_name=body.class_name,
        annotation_collection_name=body.annotation_collection_name,
    )
    _notify_listener(listener=listener, session=session, result=result)
    return result


@bulk_create_classifications_router.post(
    "/annotations/classifications/bulk_create_by_filter",
    response_model=BulkCreateClassificationsResult,
    status_code=HTTP_STATUS_CREATED,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def bulk_create_classifications_by_filter(
    collection: Annotated[
        CollectionTable,
        Path(title="collection Id"),
        Depends(get_and_validate_collection_id),
    ],
    session: SessionDep,
    body: Annotated[BulkCreateClassificationsByFilterInput, Body()],
    listener: AnnotationListenerDep,
) -> BulkCreateClassificationsResult:
    """Bulk-create classification annotations for filtered samples."""
    result = annotation_resolver.bulk_create_classifications(
        session=session,
        parent_collection_id=collection.collection_id,
        parent_sample_ids_query=grid_filter_sample_ids.build_sample_ids_query(
            session=session,
            collection_id=collection.collection_id,
            grid_filter=body.filter,
        ),
        class_name=body.class_name,
        annotation_collection_name=body.annotation_collection_name,
    )
    _notify_listener(listener=listener, session=session, result=result)
    return result


def _notify_listener(
    listener: AnnotationListener, session: Session, result: BulkCreateClassificationsResult
) -> None:
    annotation_listener.notify(
        listener=listener,
        session=session,
        sample_ids=annotation_resolver.get_parent_sample_ids(
            session=session, annotation_ids=result.created_annotation_ids
        ),
    )


def _build_sample_ids_query(
    collection_id: UUID,
    sample_ids: Sequence[UUID],
) -> SelectOfScalar[UUID]:
    return (
        select(SampleTable.sample_id)
        .where(SampleTable.collection_id == collection_id)
        .where(db_array.in_array(column=col(SampleTable.sample_id), values=sample_ids))
    )
