"""A job runner with one worker thread in the Studio process."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol
from uuid import UUID

from pydantic import JsonValue

from lightly_studio.models.job import JobStatus, JobView

logger = logging.getLogger(__name__)


class ProgressCallback(Protocol):
    """Reports the progress of a job."""

    def __call__(self, current: int, total: int) -> None:
        """Set the progress of the job to `current` of `total` steps."""


JobFunction = Callable[[ProgressCallback], JsonValue]


class InProcessJobRunner:
    """Runs background jobs one at a time, in the order of submission, in the Studio process.

    One job at a time prevents write conflicts between jobs. The job states are in memory only.
    """

    def __init__(self) -> None:
        """Create the runner."""
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lightly-job")
        self._jobs: dict[UUID, JobView] = {}
        self._jobs_lock = threading.Lock()

    def submit(self, job_function: JobFunction) -> UUID:
        """Add a job to the queue and return its ID."""
        job_id = uuid.uuid4()
        with self._jobs_lock:
            self._jobs[job_id] = JobView(job_id=job_id, status=JobStatus.QUEUED)
        self._executor.submit(self._run, job_id, job_function)
        return job_id

    def get(self, job_id: UUID) -> JobView | None:
        """Return the state of a job, or None if the job does not exist."""
        with self._jobs_lock:
            job = self._jobs.get(job_id)
            # A deep copy keeps the stored result safe from changes by the caller.
            return None if job is None else job.model_copy(deep=True)

    def shutdown(self) -> None:
        """Wait until the queued and running jobs end, then stop the worker thread."""
        self._executor.shutdown(wait=True)

    def _run(self, job_id: UUID, job_function: JobFunction) -> None:
        def report_progress(current: int, total: int) -> None:
            self._update(job_id=job_id, progress_current=current, progress_total=total)

        self._update(job_id=job_id, status=JobStatus.RUNNING)
        try:
            result = job_function(report_progress)
            self._update(job_id=job_id, status=JobStatus.SUCCEEDED, result=result)
        except BaseException as error:
            logger.exception("Job %s failed.", job_id)
            error_message = f"{type(error).__name__}: {error}"
            self._update(job_id=job_id, status=JobStatus.FAILED, error=error_message)

    def _update(self, job_id: UUID, **changes: JsonValue) -> None:
        with self._jobs_lock:
            self._jobs[job_id] = JobView.model_validate(self._jobs[job_id].model_dump() | changes)
