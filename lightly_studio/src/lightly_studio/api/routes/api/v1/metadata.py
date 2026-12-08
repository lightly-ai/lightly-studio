"""v1 routes that compute metadata of the samples of a collection as background jobs."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import jobs
from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_ACCEPTED
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.jobs import compute_jobs
from lightly_studio.models.compute_job import ComputeSimilarityBody, ComputeTypicalityBody
from lightly_studio.models.job import JobStartedView
from lightly_studio.resolvers import collection_embedding_model_resolver
from lightly_studio.services import compute_metadata_service

metadata_router = APIRouter()


@metadata_router.post(
    "/collections/{collection_id}/metadata:computeTypicality",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=compute_jobs.COMPUTE_TYPICALITY))],
)
def v1_compute_typicality(
    session: SessionDep, collection_id: UUID, body: ComputeTypicalityBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that computes the typicality of each sample and stores it as metadata.

    The job result is None. An embedding model that does not exist gives status 400.
    """
    # Raises before the job starts, so that the client gets the same error as in local mode.
    collection_embedding_model_resolver.get_model_id_by_name(
        session=session, collection_id=collection_id, embedding_model_name=body.embedding_model_name
    )
    return jobs.start_job(
        runner=runner,
        job_name=compute_jobs.COMPUTE_TYPICALITY,
        collection_id=collection_id,
        body=body,
    )


@metadata_router.post(
    "/collections/{collection_id}/metadata:computeSimilarity",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=compute_jobs.COMPUTE_SIMILARITY))],
)
def v1_compute_similarity(
    session: SessionDep, collection_id: UUID, body: ComputeSimilarityBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that computes the similarity of each sample to the tagged samples.

    The job stores the values as metadata. The job result is the metadata key for the values.
    A query tag or an embedding model that does not exist gives status 400.
    """
    # Raises before the job starts, so that the client gets the same error as in local mode.
    compute_metadata_service.get_query_tag_id(
        session=session, collection_id=collection_id, query_tag_name=body.query_tag_name
    )
    collection_embedding_model_resolver.get_model_id_by_name(
        session=session, collection_id=collection_id, embedding_model_name=body.embedding_model_name
    )
    return jobs.start_job(
        runner=runner,
        job_name=compute_jobs.COMPUTE_SIMILARITY,
        collection_id=collection_id,
        body=body,
    )
