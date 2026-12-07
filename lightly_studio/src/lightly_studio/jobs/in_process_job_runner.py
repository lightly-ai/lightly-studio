"""A job runner with one worker thread in the Studio process."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

from pydantic import JsonValue

from lightly_studio.jobs import job_registry
from lightly_studio.jobs.job_function import JobFunction, JobInput
from lightly_studio.models.job import JobStatus, JobView

logger = logging.getLogger(__name__)


class InProcessJobRunner:
    """Runs background jobs one at a time, in the order of submission, in the Studio process.

    One job at a time prevents write conflicts between jobs. The job states are in memory only.
    """

    def __init__(self) -> None:
        """Create the runner."""
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lightly-job")
        self._jobs: dict[UUID, JobView] = {}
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
            self._jobs[job_id] = JobView(job_id=job_id, status=JobStatus.QUEUED)
        self._executor.submit(self._run, job_id, definition.function, validated_input)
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
            self._update(job_id=job_id, status=JobStatus.FAILED, error=error_message)

    def _update(self, job_id: UUID, **changes: JsonValue) -> None:
        with self._jobs_lock:
            self._jobs[job_id] = JobView.model_validate(self._jobs[job_id].model_dump() | changes)
