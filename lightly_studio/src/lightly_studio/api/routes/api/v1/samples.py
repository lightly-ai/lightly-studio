"""v1 routes to query, get and look up samples, to get and set metadata and fields, to sample."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from lightly_studio.api.dependencies import authorization, jobs
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuard, SampleWriteGuardDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_ACCEPTED, HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.dataset import fsspec_lister, media_path
from lightly_studio.errors import NotFoundError, SampleFieldError
from lightly_studio.jobs import compute_jobs
from lightly_studio.metadata import metadata_arrow
from lightly_studio.models.collection import SampleType
from lightly_studio.models.compute_job import SamplingBody, SamplingJobBody
from lightly_studio.models.job import JobStartedView
from lightly_studio.models.sample_query import (
    GroupComponentResponse,
    MetadataBatchGetRequest,
    MetadataBatchGetResponse,
    MetadataQueryBody,
    MetadataRecord,
    MetadataUpdateRequest,
    SampleBatchGetRequest,
    SampleBatchGetResponse,
    SampleFieldsUpdateRequest,
    SampleLookupRequest,
    SampleLookupResponse,
    SamplePage,
    SampleQueryRequest,
)
from lightly_studio.resolvers import (
    image_resolver,
    metadata_resolver,
    sample_resolver,
    video_resolver,
)
from lightly_studio.services import metadata_query_service
from lightly_studio.services.sample_services import sample_query_service, sample_records

samples_router = APIRouter()


@samples_router.post("/collections/{collection_id}/samples:query", response_model=SamplePage)
def v1_query_samples(
    session: SessionDep, collection_id: UUID, request: SampleQueryRequest
) -> SamplePage:
    """Get one page of the samples of an image, video, video frame or group collection.

    A collection that does not exist gives status 404. A collection of another sample type gives
    status 400.
    """
    collections.get_collection(session=session, collection_id=collection_id)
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
    "/collections/{collection_id}/samples:lookup", response_model=SampleLookupResponse
)
def v1_lookup_samples(
    session: SessionDep, collection_id: UUID, request: SampleLookupRequest
) -> SampleLookupResponse:
    """Get the sample IDs of the images of a collection by file path.

    Paths without an image in the collection are not in the result. A collection that does not
    exist gives status 404. A collection that is not an image collection gives status 400.
    """
    collection = collections.get_collection(session=session, collection_id=collection_id)
    if collection.sample_type != SampleType.IMAGE:
        raise ValueError(f"Collection {collection_id} is not an image collection.")
    sample_ids = image_resolver.get_sample_ids_by_paths(
        session=session, collection_id=collection_id, file_paths_abs=request.file_paths
    )
    return SampleLookupResponse(sample_ids=sample_ids)


@samples_router.get("/collections/{collection_id}/video_stems", response_model=SampleLookupResponse)
def v1_get_video_stems(session: SessionDep, collection_id: UUID) -> SampleLookupResponse:
    """Get the sample IDs of all videos of a collection by file name stem.

    Two videos with the same stem give status 400. A collection that does not exist gives
    status 404. A collection that is not a video collection gives status 400.
    """
    collection = collections.get_collection(session=session, collection_id=collection_id)
    if collection.sample_type != SampleType.VIDEO:
        raise ValueError(f"Collection {collection_id} is not a video collection.")
    sample_ids = video_resolver.get_sample_ids_by_stems(
        session=session, collection_id=collection_id
    )
    return SampleLookupResponse(sample_ids=sample_ids)


# The key is a query parameter, because a component name can contain a slash.
@samples_router.get("/samples/{sample_id}/component", response_model=GroupComponentResponse)
def v1_read_group_component(
    session: SessionDep, sample_id: UUID, key: str
) -> GroupComponentResponse:
    """Get the component of a group sample for a key, without included data.

    A key that is not in the group schema, or a group sample that does not exist, gives status
    404. A group without a sample for the key gives a component with the sample None.
    """
    try:
        return sample_records.get_group_component(
            session=session, group_sample_id=sample_id, key=key
        )
    except KeyError as error:
        raise NotFoundError(error.args[0]) from error


@samples_router.post("/samples:batchGetMetadata", response_model=MetadataBatchGetResponse)
def v1_batch_get_metadata(
    session: SessionDep, request: MetadataBatchGetRequest
) -> MetadataBatchGetResponse:
    """Get the metadata of samples. A sample without a metadata row is not in the result."""
    rows = metadata_resolver.get_by_sample_ids(session=session, sample_ids=request.sample_ids)
    return MetadataBatchGetResponse(
        metadata={
            row.sample_id: MetadataRecord(data=row.data, metadata_schema=row.metadata_schema)
            for row in rows
        }
    )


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


@samples_router.post(
    "/samples:updateFields",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_UPDATE))],
)
def v1_update_sample_fields(session: SessionDep, request: SampleFieldsUpdateRequest) -> None:
    """Set fields of samples of one sample type.

    A field that the sample type cannot set, or a value that cannot be converted to the type of
    its field, gives status 400. A `file_path_abs` that is not an image or a video on the server or
    in a cloud bucket also gives status 400. A sample ID that does not exist or that has a
    different sample type changes nothing.
    """
    _check_file_paths(request=request)
    sample_resolver.update_fields(
        session=session,
        sample_type=request.sample_type,
        sample_fields=[(sample.sample_id, sample.fields) for sample in request.samples],
    )


@samples_router.post(
    "/collections/{collection_id}/metadata:query", response_class=StreamingResponse
)
def v1_query_metadata(collection_id: UUID, body: MetadataQueryBody) -> StreamingResponse:
    """Stream the metadata of the matching samples, in the order of the request.

    The collection has images, videos, video frames or groups. The response is an Arrow stream
    with the columns `sample_id` and `metadata`. A collection that does not exist gives status
    404. A collection with samples of another type gives status 400.
    """
    # Avoid SessionDep: it keeps a connection open until the download ends.
    return StreamingResponse(
        content=metadata_query_service.stream_metadata(collection_id=collection_id, query=body),
        media_type=metadata_arrow.MEDIA_TYPE,
    )


@samples_router.post(
    "/collections/{collection_id}/samples:runSampling",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=compute_jobs.SAMPLING))],
)
def v1_run_sampling(
    session: SessionDep,
    collection_id: UUID,
    body: SamplingBody,
    runner: JobRunnerDep,
    write_guard: SampleWriteGuardDep,
) -> JobStartedView:
    """Start a job that samples from the matching samples and tags the result.

    The collection has images, videos, video frames or groups. The job result is None. A config
    of another collection, or a collection with samples of another type, gives status 400.
    """
    body.check_collection(collection_id=collection_id)
    sample_type = sample_query_service.get_sample_type(session=session, collection_id=collection_id)
    job_body = SamplingJobBody(
        config=body.config,
        request=body.request,
        limit=body.limit,
        checked_sample_ids=_get_checked_sample_ids(
            session=session,
            collection_id=collection_id,
            sample_type=sample_type,
            body=body,
            write_guard=write_guard,
        ),
    )
    return jobs.start_job(
        runner=runner, job_name=compute_jobs.SAMPLING, collection_id=collection_id, body=job_body
    )


def _get_checked_sample_ids(
    session: Session,
    collection_id: UUID,
    sample_type: SampleType,
    body: SamplingBody,
    write_guard: SampleWriteGuard,
) -> list[UUID] | None:
    """Check a tag write to the matching samples. The job runs later and has no user to check."""
    if not write_guard.has_check:
        return None
    sample_ids = sample_query_service.get_sample_ids(
        session=session,
        collection_id=collection_id,
        sample_type=sample_type,
        request=body.request,
        limit=body.limit,
    )
    write_guard.check_samples(action=Action.TAG_WRITE, sample_ids=sample_ids)
    return sample_ids


def _check_file_paths(request: SampleFieldsUpdateRequest) -> None:
    # The media routes send the file at this path to the client. This check keeps other files out.
    if request.sample_type == SampleType.IMAGE:
        media_name, extensions = "an image", fsspec_lister.IMAGE_EXTENSIONS
    elif request.sample_type == SampleType.VIDEO:
        media_name, extensions = "a video", media_path.VIDEO_EXTENSIONS
    else:
        return
    for sample in request.samples:
        path = sample.fields.get("file_path_abs")
        # The resolver rejects a path that is not a string.
        if isinstance(path, str) and not media_path.is_media_file(path=path, extensions=extensions):
            # The logs and the analytics get the error. A path can contain credentials.
            raise SampleFieldError(
                f"The file of sample {sample.sample_id} is not {media_name} on the server or in a "
                "cloud bucket."
            )
