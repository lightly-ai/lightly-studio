"""The interface of a job runner and the job runner of this process."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner, JobFunction
from lightly_studio.models.job import JobView


class JobRunner(Protocol):
    """Runs long operations as background jobs."""

    def submit(self, job_function: JobFunction) -> UUID:
        """Add a job to the queue and return its ID."""

    def get(self, job_id: UUID) -> JobView | None:
        """Return the state of a job, or None if the job does not exist."""


# The thread pool starts its worker thread at the first submit, not here.
_JOB_RUNNER: JobRunner = InProcessJobRunner()


def get_job_runner() -> JobRunner:
    """Return the job runner of this process."""
    return _JOB_RUNNER
