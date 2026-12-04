"""The background jobs that a job runner can start, by name."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import ConfigDict, JsonValue, TypeAdapter

from lightly_studio.api.dependencies.authorization import Action

JobInput = dict[str, JsonValue]

_JOB_INPUT_ADAPTER: TypeAdapter[JobInput] = TypeAdapter(
    JobInput, config=ConfigDict(allow_inf_nan=False)
)


class ProgressCallback(Protocol):
    """Reports the progress of a job."""

    def __call__(self, current: int, total: int) -> None:
        """Set the progress of the job to `current` of `total` steps."""


class JobFunction(Protocol):
    """The code of a job."""

    def __call__(self, job_input: JobInput, report_progress: ProgressCallback, /) -> JsonValue:
        """Run the job and return its JSON result."""


@dataclass(frozen=True)
class JobDefinition:
    """A job that a job runner can start.

    Attributes:
        name: The name that starts the job.
        action: The action that the route which starts the job requires.
        function: The code of the job.
    """

    name: str
    action: Action
    function: JobFunction


JOB_DEFINITIONS: dict[str, JobDefinition] = {}


def get_job_definition(job_name: str) -> JobDefinition:
    """Return the definition of a job.

    Raises:
        ValueError: If no job has the name `job_name`.
    """
    job_definition = JOB_DEFINITIONS.get(job_name)
    if job_definition is None:
        raise ValueError(f"Job '{job_name}' does not exist.")
    return job_definition


def validate_job_input(job_input: JobInput) -> JobInput:
    """Return a validated copy of the job input.

    The copy keeps the job from sharing objects with the caller.

    Raises:
        ValidationError: If a value in the job input is not a JSON value.
    """
    return _JOB_INPUT_ADAPTER.validate_python(job_input)
