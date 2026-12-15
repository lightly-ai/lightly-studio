"""v1 routes that add samples to a collection as background jobs."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import jobs
from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_ACCEPTED
from lightly_studio.jobs import ingestion_jobs
from lightly_studio.models.ingestion_job import (
    AddImagesFromPathBody,
    AddMcapsFromPathBody,
    AddVideosFromPathBody,
)
from lightly_studio.models.job import JobStartedView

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
