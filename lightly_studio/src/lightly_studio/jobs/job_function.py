"""The types that the code of a background job uses."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from pydantic import JsonValue

JobInput = dict[str, JsonValue]


class ProgressCallback(Protocol):
    """Reports the progress of a job."""

    def __call__(self, current: int, total: int) -> None:
        """Set the progress of the job to `current` of `total` steps."""


class JobFunction(Protocol):
    """The code of a job."""

    def __call__(self, job_input: JobInput, report_progress: ProgressCallback, /) -> JsonValue:
        """Run the job and return its JSON result."""


def get_collection_id(job_input: JobInput) -> UUID:
    """Return the collection ID that each job input has."""
    return UUID(str(job_input["collection_id"]))
