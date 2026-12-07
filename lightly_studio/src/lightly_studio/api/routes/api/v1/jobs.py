"""v1 route to follow a background job."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.errors import NotFoundError
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.job_runner import JobRunner
from lightly_studio.models.job import JobView

jobs_router = APIRouter()


@jobs_router.get("/jobs/{job_id}")
def v1_read_job(
    job_id: UUID, runner: Annotated[JobRunner, Depends(job_runner.get_job_runner)]
) -> JobView:
    """Get the status, the progress and the result of a job."""
    job = runner.get(job_id=job_id)
    if job is None:
        raise NotFoundError(f"Job {job_id} does not exist.")
    return job
