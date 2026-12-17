"""Helpers for the job tests."""

from __future__ import annotations

from pytest_mock import MockerFixture

from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.jobs import job_registry
from lightly_studio.jobs.job_function import JobFunction
from lightly_studio.jobs.job_registry import JobDefinition


def register_job(mocker: MockerFixture, job_name: str, function: JobFunction) -> str:
    """Register a job under `job_name` for the duration of the test and return the name."""
    definition = JobDefinition(name=job_name, action=Action.OPERATOR_RUN, function=function)
    mocker.patch.dict(job_registry.JOB_DEFINITIONS, {job_name: definition})
    return job_name
