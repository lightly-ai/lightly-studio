"""The dependencies of the v1 routes that start a background job, and the function to start it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from pydantic import BaseModel

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Policy
from lightly_studio.api.dependencies.identity import Identity
from lightly_studio.jobs import job_registry, job_runner
from lightly_studio.jobs.job_runner import JobRunner
from lightly_studio.models.job import JobStartedView

JobRunnerDep = Annotated[JobRunner, Depends(job_runner.get_job_runner)]


def require_job_action(job_name: str) -> Callable[[Identity, Policy], None]:
    """Return the dependency that rejects a user who may not do the action of a job.

    The dependency authorizes the submission of the job. The runner does not check the action
    again. The action comes from the job definition, so that a runner that checks it later uses
    the same action.
    Usage: `@router.post(..., dependencies=[Depends(require_job_action(job_name=...))])`.

    Raises:
        ValueError: If no job has the name `job_name`.
    """
    definition = job_registry.get_job_definition(job_name=job_name)
    return authorization.require(action=definition.action)


def start_job(
    runner: JobRunner, job_name: str, collection_id: UUID, body: BaseModel
) -> JobStartedView:
    """Submit a job. Its input is the JSON form of `body` with the key `collection_id` added.

    Each job input has the key `collection_id`, so that a runner can store the dataset of the job.
    """
    job_input = {**body.model_dump(mode="json"), "collection_id": str(collection_id)}
    return JobStartedView(job_id=runner.submit(job_name=job_name, job_input=job_input))
