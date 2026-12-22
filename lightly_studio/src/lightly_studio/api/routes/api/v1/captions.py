"""v1 routes to get, add and delete the captions of samples."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED, HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.caption import (
    CaptionAddRequest,
    CaptionAddResponse,
    CaptionBatchGetRequest,
    CaptionBatchGetResponse,
    CaptionDeleteRequest,
    CaptionView,
)
from lightly_studio.resolvers import caption_resolver

captions_router = APIRouter()


@captions_router.post("/captions:batchGet", response_model=CaptionBatchGetResponse)
def v1_batch_get_captions(
    session: SessionDep, request: CaptionBatchGetRequest
) -> CaptionBatchGetResponse:
    """Get the captions of samples."""
    captions = caption_resolver.get_by_parent_sample_ids(
        session=session, parent_sample_ids=request.parent_sample_ids
    )
    return CaptionBatchGetResponse(
        captions=[CaptionView.model_validate(caption) for caption in captions]
    )


@captions_router.post(
    "/collections/{collection_id}/captions:add",
    status_code=HTTP_STATUS_CREATED,
    response_model=CaptionAddResponse,
    dependencies=[Depends(authorization.require(action=Action.CAPTION_WRITE))],
)
def v1_add_captions(
    session: SessionDep,
    collection_id: UUID,
    request: CaptionAddRequest,
    write_guard: SampleWriteGuardDep,
) -> CaptionAddResponse:
    """Add captions to samples of a collection."""
    collections.get_collection(session=session, collection_id=collection_id)
    parent_sample_ids = [caption.parent_sample_id for caption in request.captions]
    collections.validate_samples_in_collection(
        session=session,
        collection_id=collection_id,
        sample_ids=parent_sample_ids,
    )
    write_guard.check_samples(action=Action.CAPTION_WRITE, sample_ids=parent_sample_ids)
    caption_ids = caption_resolver.create_many(
        session=session, parent_collection_id=collection_id, captions=request.captions
    )
    return CaptionAddResponse(caption_ids=caption_ids)


@captions_router.post(
    "/captions:delete",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.CAPTION_WRITE))],
)
def v1_delete_captions(
    session: SessionDep, request: CaptionDeleteRequest, write_guard: SampleWriteGuardDep
) -> None:
    """Delete captions by ID.

    A caption that does not exist gives status 400. Then no caption is deleted.
    """
    write_guard.check_captions(caption_ids=request.caption_ids)
    captions = caption_resolver.get_by_ids(session=session, sample_ids=request.caption_ids)
    existing_ids = {caption.sample_id for caption in captions}
    if existing_ids != set(request.caption_ids):
        raise ValueError("A caption does not exist.")
    caption_resolver.delete_many(session=session, sample_ids=request.caption_ids)
