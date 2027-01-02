"""v1 routes that add samples to a collection as background jobs."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import jobs
from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_ACCEPTED
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.jobs import ingestion_jobs
from lightly_studio.models.collection import SampleType
from lightly_studio.models.ingestion_job import (
    AddImagesBody,
    AddImagesFromPathBody,
    AddMcapsFromPathBody,
    AddVideosBody,
    AddVideosFromPathBody,
    EmbedAnnotationsBody,
    EmbedSamplesBody,
)
from lightly_studio.models.job import JobStartedView
from lightly_studio.resolvers import collection_resolver

ingestion_router = APIRouter()


@ingestion_router.post(
    "/collections/{collection_id}/samples:addImagesFromPath",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.ADD_IMAGES_FROM_PATH))],
)
def v1_add_images_from_path(
    collection_id: UUID, body: AddImagesFromPathBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that adds the raw images from a path to a collection.

    The files are not uploaded, so the path must be on the server or in a cloud bucket. The job
    result is None. A path that does not exist makes the job fail with a `ValueError`.
    """
    return jobs.start_job(
        runner=runner,
        job_name=ingestion_jobs.ADD_IMAGES_FROM_PATH,
        collection_id=collection_id,
        body=body,
    )


@ingestion_router.post(
    "/collections/{collection_id}/samples:addVideosFromPath",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.ADD_VIDEOS_FROM_PATH))],
)
def v1_add_videos_from_path(
    collection_id: UUID, body: AddVideosFromPathBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that adds the raw videos from a path to a collection. The job result is None."""
    return jobs.start_job(
        runner=runner,
        job_name=ingestion_jobs.ADD_VIDEOS_FROM_PATH,
        collection_id=collection_id,
        body=body,
    )


@ingestion_router.post(
    "/collections/{collection_id}/samples:addMcapsFromPath",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.ADD_MCAPS_FROM_PATH))],
)
def v1_add_mcaps_from_path(
    collection_id: UUID, body: AddMcapsFromPathBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that indexes the MCAP recordings under a path into an MCAP dataset.

    The collection is the root collection of the dataset. The job result is None.
    """
    return jobs.start_job(
        runner=runner,
        job_name=ingestion_jobs.ADD_MCAPS_FROM_PATH,
        collection_id=collection_id,
        body=body,
    )


@ingestion_router.post(
    "/collections/{collection_id}/samples:addImages",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.ADD_IMAGES))],
)
def v1_add_images(collection_id: UUID, body: AddImagesBody, runner: JobRunnerDep) -> JobStartedView:
    """Start a job that adds images with known dimensions to a collection.

    The job result is the JSON of `AddImagesResult`.
    """
    return jobs.start_job(
        runner=runner, job_name=ingestion_jobs.ADD_IMAGES, collection_id=collection_id, body=body
    )


@ingestion_router.post(
    "/collections/{collection_id}/samples:addVideos",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.ADD_VIDEOS))],
)
def v1_add_videos(collection_id: UUID, body: AddVideosBody, runner: JobRunnerDep) -> JobStartedView:
    """Start a job that adds videos from a list of file paths to a collection.

    The job result maps each file path to the sample ID of its new video.
    """
    return jobs.start_job(
        runner=runner, job_name=ingestion_jobs.ADD_VIDEOS, collection_id=collection_id, body=body
    )


@ingestion_router.post(
    "/collections/{collection_id}/samples:embedImages",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.EMBED_IMAGES))],
)
def v1_embed_images(
    session: SessionDep, collection_id: UUID, body: EmbedSamplesBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that computes embeddings for images with the default model of the collection.

    The images of the collection without an embedding of the default model get one too. The job
    result is None. A sample of a different collection gives status 400.
    """
    collections.validate_samples_in_collection(
        session=session, collection_id=collection_id, sample_ids=body.sample_ids
    )
    return jobs.start_job(
        runner=runner, job_name=ingestion_jobs.EMBED_IMAGES, collection_id=collection_id, body=body
    )


@ingestion_router.post(
    "/collections/{collection_id}/samples:embedVideos",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.EMBED_VIDEOS))],
)
def v1_embed_videos(
    session: SessionDep, collection_id: UUID, body: EmbedSamplesBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that computes embeddings for videos. The job result is None.

    The videos of the collection without an embedding of the default model get one too. A sample
    of a different collection gives status 400.
    """
    collections.validate_samples_in_collection(
        session=session, collection_id=collection_id, sample_ids=body.sample_ids
    )
    return jobs.start_job(
        runner=runner, job_name=ingestion_jobs.EMBED_VIDEOS, collection_id=collection_id, body=body
    )


@ingestion_router.post(
    "/collections/{collection_id}/samples:embedAnnotations",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=ingestion_jobs.EMBED_ANNOTATIONS))],
)
def v1_embed_annotations(
    session: SessionDep, collection_id: UUID, body: EmbedAnnotationsBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that computes embeddings for the annotations of an annotation source.

    The collection is the annotation source. Only the annotations without an embedding get one.
    The job result is None. A collection that does not exist or is not an annotation source gives
    status 400.
    """
    collection_resolver.check_collection_type(
        session=session, collection_id=collection_id, expected_type=SampleType.ANNOTATION
    )
    return jobs.start_job(
        runner=runner,
        job_name=ingestion_jobs.EMBED_ANNOTATIONS,
        collection_id=collection_id,
        body=body,
    )
