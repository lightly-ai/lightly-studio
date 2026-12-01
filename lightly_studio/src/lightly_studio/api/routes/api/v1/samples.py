"""v1 routes to query samples, to get samples by ID and to set the metadata of samples."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import (
    MetadataUpdateRequest,
    SampleBatchGetRequest,
    SampleBatchGetResponse,
    SamplePage,
    SampleQueryRequest,
)
from lightly_studio.resolvers import metadata_resolver
from lightly_studio.services.sample_services import sample_query_service, sample_records

samples_router = APIRouter()


@samples_router.post("/collections/{collection_id}/samples:query", response_model=SamplePage)
def v1_query_samples(
    session: SessionDep, collection_id: UUID, request: SampleQueryRequest
) -> SamplePage:
    """Get one page of the samples of an image collection."""
    collection = collections.get_collection(session=session, collection_id=collection_id)
    if collection.sample_type != SampleType.IMAGE:
        raise ValueError("The sample query supports only image collections.")
    return sample_query_service.query_samples(
        session=session, collection_id=collection_id, request=request
    )


@samples_router.post("/samples:batchGet", response_model=SampleBatchGetResponse)
def v1_batch_get_samples(
    session: SessionDep, request: SampleBatchGetRequest
) -> SampleBatchGetResponse:
    """Get samples of one sample type by ID.

    The samples are in the order of `sample_ids`. An ID that is two times in `sample_ids` gives
    two samples. IDs without a sample of the type are not in the result. A sample type without
    records, for example `annotation`, gives status 422.
    """
    records = sample_records.get_records(
        session=session,
        sample_type=request.sample_type,
        sample_ids=request.sample_ids,
        include=request.include,
    )
    return SampleBatchGetResponse.model_validate({"samples": records})


@samples_router.post(
    "/samples:updateMetadata",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.METADATA_WRITE))],
)
def v1_update_metadata(session: SessionDep, request: MetadataUpdateRequest) -> None:
    """Merge new metadata into the metadata of samples.

    A value with a type other than the type of its key gives status 400.
    """
    metadata_resolver.bulk_update_metadata(
        session=session,
        sample_metadata=[
            (sample.sample_id, sample.metadata.to_values()) for sample in request.samples
        ],
    )
