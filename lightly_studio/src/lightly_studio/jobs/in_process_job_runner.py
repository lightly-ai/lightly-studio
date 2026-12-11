"""A job runner with one worker thread in the Studio process."""

from __future__ import annotations

import contextvars
import logging
import threading
import time
import uuid
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

from pydantic import JsonValue

from lightly_studio.errors import QueryExprError
from lightly_studio.jobs import job_registry
from lightly_studio.jobs.job_function import JobFunction, JobInput
from lightly_studio.models.job import JobStatus, JobView

logger = logging.getLogger(__name__)

THREAD_NAME_PREFIX = "lightly-job"

# A client reads the state of a finished job soon after the job ends.
FINISHED_JOB_RETENTION_SECONDS = 60 * 60
_FINISHED_STATUSES = frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED})

# The errors that the exception handlers of the routes convert to status 400.
_INVALID_INPUT_ERRORS = (ValueError, QueryExprError)


class InProcessJobRunner:
    """Runs background jobs one at a time, in the order of submission, in the Studio process.

    One job at a time prevents write conflicts between jobs. The job states are in the memory of
    one process, so the server must run with one worker process. The runner removes the state of
    a job `FINISHED_JOB_RETENTION_SECONDS` after the job ends.
    """

    def __init__(self) -> None:
        """Create the runner."""
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=THREAD_NAME_PREFIX)
        self._jobs: dict[UUID, JobView] = {}
        self._finish_times: dict[UUID, float] = {}
        self._jobs_lock = threading.Lock()

    def submit(self, job_name: str, job_input: Mapping[str, JsonValue]) -> UUID:
        """Add a job to the queue and return its ID.

        Raises:
            ValueError: If the job name is unknown.
            ValidationError: If a value in the job input is not a JSON value.
        """
        definition = job_registry.get_job_definition(job_name=job_name)
        validated_input = job_registry.validate_job_input(job_input=job_input)
        job_id = uuid.uuid4()
        with self._jobs_lock:
            self._remove_old_jobs()
            self._jobs[job_id] = JobView(job_id=job_id, status=JobStatus.QUEUED)
        # The job runs with the context variables of the caller, for example the change log actor.
        caller_context = contextvars.copy_context()
        self._executor.submit(
            caller_context.run, self._run, job_id, definition.function, validated_input
        )
        return job_id

    def get(self, job_id: UUID) -> JobView | None:
        """Return the state of a job, or None if the job does not exist."""
        with self._jobs_lock:
            self._remove_old_jobs()
            job = self._jobs.get(job_id)
            # A deep copy keeps the stored result safe from changes by the caller.
            return None if job is None else job.model_copy(deep=True)

    def shutdown(self) -> None:
        """Wait until the queued and running jobs end, then stop the worker thread."""
        self._executor.shutdown(wait=True)

    def _run(self, job_id: UUID, job_function: JobFunction, job_input: JobInput) -> None:
        def report_progress(current: int, total: int) -> None:
            self._update(job_id=job_id, progress_current=current, progress_total=total)

        self._update(job_id=job_id, status=JobStatus.RUNNING)
        try:
            result = job_function(job_input, report_progress)
            self._update(job_id=job_id, status=JobStatus.SUCCEEDED, result=result)
        except BaseException as error:
            logger.exception("Job %s failed.", job_id)
            error_message = f"{type(error).__name__}: {error}"
            self._update(
                job_id=job_id,
                status=JobStatus.FAILED,
                error=error_message,
                invalid_input=isinstance(error, _INVALID_INPUT_ERRORS),
            )

    def _update(self, job_id: UUID, **changes: JsonValue) -> None:
        with self._jobs_lock:
            job = JobView.model_validate(self._jobs[job_id].model_dump() | changes)
            self._jobs[job_id] = job
            if job.status in _FINISHED_STATUSES:
                self._finish_times[job_id] = time.monotonic()

    def _remove_old_jobs(self) -> None:
        """Remove the finished jobs that are older than the retention. Hold the lock to call it."""
        oldest_kept_finish_time = time.monotonic() - FINISHED_JOB_RETENTION_SECONDS
        old_job_ids = [
            job_id
            for job_id, finish_time in self._finish_times.items()
            if finish_time < oldest_kept_finish_time
        ]
        for job_id in old_job_ids:
            del self._jobs[job_id]
            del self._finish_times[job_id]
