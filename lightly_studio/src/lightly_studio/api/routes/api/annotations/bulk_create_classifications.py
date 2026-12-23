"""Bulk create classification annotation routes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from fastapi.params import Body
from pydantic import BaseModel
from sqlmodel import col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import AnnotationListenerDep
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.api.collection import get_and_validate_collection_id
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED
from lightly_studio.database import db_array
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.collection import CollectionTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import grid_filter_sample_ids
from lightly_studio.resolvers.annotation_resolver.bulk_create_classifications import (
    BulkCreateClassificationsResult,
)
from lightly_studio.resolvers.grid_filter import GridFilter
from lightly_studio.services import annotations_service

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
    write_guard: SampleWriteGuardDep,
) -> BulkCreateClassificationsResult:
    """Bulk-create classification annotations for selected samples."""
    sample_ids_query = _build_sample_ids_query(
        collection_id=collection.collection_id,
        sample_ids=body.sample_ids,
    )
    checked_sample_ids_query = write_guard.check_query(
        action=Action.ANNOTATION_WRITE, sample_ids_query=sample_ids_query
    )
    result = annotations_service.bulk_create_classifications(
        session=session,
        parent_collection_id=collection.collection_id,
        parent_sample_ids_query=checked_sample_ids_query,
        class_name=body.class_name,
        annotation_collection_name=body.annotation_collection_name,
    )
    annotation_listener.notify_annotations(
        listener=listener, session=session, annotation_ids=result.created_annotation_ids
    )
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
    write_guard: SampleWriteGuardDep,
) -> BulkCreateClassificationsResult:
    """Bulk-create classification annotations for filtered samples."""
    sample_ids_query = grid_filter_sample_ids.build_sample_ids_query(
        session=session,
        collection_id=collection.collection_id,
        grid_filter=body.filter,
    )
    checked_sample_ids_query = write_guard.check_query(
        action=Action.ANNOTATION_WRITE, sample_ids_query=sample_ids_query
    )
    result = annotations_service.bulk_create_classifications(
        session=session,
        parent_collection_id=collection.collection_id,
        parent_sample_ids_query=checked_sample_ids_query,
        class_name=body.class_name,
        annotation_collection_name=body.annotation_collection_name,
    )
    annotation_listener.notify_annotations(
        listener=listener, session=session, annotation_ids=result.created_annotation_ids
    )
    return result


def _build_sample_ids_query(
    collection_id: UUID,
    sample_ids: Sequence[UUID],
) -> SelectOfScalar[UUID]:
    return (
        select(SampleTable.sample_id)
        .where(SampleTable.collection_id == collection_id)
        .where(db_array.in_array(column=col(SampleTable.sample_id), values=sample_ids))
    )
