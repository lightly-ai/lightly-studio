"""v1 route to follow a background job."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.job import JobView

jobs_router = APIRouter()


@jobs_router.get("/jobs/{job_id}")
def v1_read_job(job_id: UUID, runner: JobRunnerDep) -> JobView:
    """Get the status, the progress and the result of a job."""
    job = runner.get(job_id=job_id)
    if job is None:
        raise NotFoundError(f"Job {job_id} does not exist.")
    return job
