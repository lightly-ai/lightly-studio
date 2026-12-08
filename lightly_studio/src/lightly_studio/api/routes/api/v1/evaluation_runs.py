"""v1 route that creates an evaluation run as a background job."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import jobs
from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_ACCEPTED
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.jobs import compute_jobs
from lightly_studio.models.compute_job import EvaluateBody
from lightly_studio.models.job import JobStartedView
from lightly_studio.services import evaluation_service

evaluation_runs_router = APIRouter()


@evaluation_runs_router.post(
    "/collections/{collection_id}/evaluation_runs",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=compute_jobs.EVALUATE))],
)
def v1_create_evaluation_run(
    session: SessionDep, collection_id: UUID, body: EvaluateBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that creates an evaluation run on the matching image samples.

    The job stores the metrics of the run. The job result is the `EvaluationResult` of the run.
    A collection that is not an image collection, or an annotation source that is not valid
    for the task, gives status 400.
    """
    evaluation_service.check_evaluation_task(
        session=session, collection_id=collection_id, task=body.task
    )
    return jobs.start_job(
        runner=runner, job_name=compute_jobs.EVALUATE, collection_id=collection_id, body=body
    )
