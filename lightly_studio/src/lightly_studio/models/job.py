"""The state of a background job."""

from __future__ import annotations

from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, JsonValue


class JobStatus(str, Enum):
    """The status of a job."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class JobView(BaseModel):
    """The state of a job."""

    # JSON has no NaN or infinity.
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    job_id: UUID
    """The ID of the job."""
    status: JobStatus
    """The status of the job."""
    progress_current: int = 0
    """The number of steps that the job completed."""
    progress_total: int | None = None
    """The number of steps of the job. None if the job did not report it."""
    result: JsonValue = None
    """The return value of the job function. None until the job succeeds."""
    error: str | None = None
    """The error message of a failed job. None if the job did not fail."""
    invalid_input: bool = False
    """True if the job failed because its input is not valid. A request gives status 400 for it."""


class JobStartedView(BaseModel):
    """The answer to a request that starts a job."""

    job_id: UUID
    """The ID of the job. Get its state from `GET /api/v1/jobs/{job_id}`."""
