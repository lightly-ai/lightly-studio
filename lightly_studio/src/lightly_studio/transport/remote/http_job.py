"""A background job on the Studio backend, followed over the v1 REST API."""

from __future__ import annotations

import time
from typing import Any
from uuid import UUID

import httpx
from pydantic import JsonValue
from tqdm import tqdm

from lightly_studio.errors import NotFoundError
from lightly_studio.models.job import JobStatus, JobView
from lightly_studio.transport.remote import http_requests

_DEFAULT_POLL_INTERVAL_SECONDS = 1.0
_ACTIVE_STATUSES = frozenset({JobStatus.QUEUED, JobStatus.RUNNING})


class JobFailedError(Exception):
    """A background job failed. The message says why."""


class Job:
    """A background job on the Studio backend.

    Attributes:
        job_id: The ID of the job.
    """

    def __init__(
        self,
        client: httpx.Client,
        job_id: UUID,
        poll_interval_seconds: float = _DEFAULT_POLL_INTERVAL_SECONDS,
    ) -> None:
        """Create the job.

        Args:
            client: The HTTP client for the Studio backend.
            job_id: The ID of the job.
            poll_interval_seconds: The time between two requests for the state of the job.
        """
        self._client = client
        self.job_id = job_id
        self._poll_interval_seconds = poll_interval_seconds

    def wait(self) -> JsonValue:
        """Wait until the job ends and show its progress. Return the result of the job.

        Raises:
            JobFailedError: If the job fails.
            NotFoundError: If the job does not exist.
        """
        with tqdm(unit="step") as progress_bar:
            job = self._wait_until_done(progress_bar=progress_bar)
        if job.status == JobStatus.FAILED:
            raise JobFailedError(job.error)
        return job.result

    def _wait_until_done(self, progress_bar: tqdm[Any]) -> JobView:
        while True:
            job = self._get()
            _show_progress(progress_bar=progress_bar, job=job)
            if job.status not in _ACTIVE_STATUSES:
                return job
            time.sleep(self._poll_interval_seconds)

    def _get(self) -> JobView:
        body = http_requests.get(client=self._client, path=f"/jobs/{self.job_id}")
        if body is None:
            raise NotFoundError(f"Job {self.job_id} does not exist.")
        return JobView.model_validate(body)


def _show_progress(progress_bar: tqdm[Any], job: JobView) -> None:
    progress_bar.total = job.progress_total
    progress_bar.n = job.progress_current
    progress_bar.refresh()
