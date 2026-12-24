"""The types that the code of a background job uses."""

from __future__ import annotations

from typing import Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel, JsonValue

JobInput = dict[str, JsonValue]

BodyT = TypeVar("BodyT", bound=BaseModel)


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


def parse_body(body_class: type[BodyT], job_input: JobInput) -> BodyT:
    """Return the body of the v1 route that started the job.

    The body models forbid unknown fields, but a job input also has the key `collection_id`.

    Raises:
        ValidationError: If the job input is not a valid body.
    """
    return body_class.model_validate(job_input, extra="ignore")
