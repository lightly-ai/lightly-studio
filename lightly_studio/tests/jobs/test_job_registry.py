from __future__ import annotations

import math
import re
import uuid
from typing import Any

import pytest
from pydantic import JsonValue, ValidationError
from pytest_mock import MockerFixture

from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.jobs import job_registry
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.jobs.job_registry import JobDefinition


def test_job_definitions() -> None:
    actions = {name: definition.action for name, definition in job_registry.JOB_DEFINITIONS.items()}

    assert actions == {
        "compute_typicality": Action.METADATA_WRITE,
        "compute_similarity": Action.METADATA_WRITE,
        "sampling": Action.SAMPLING_RUN,
        "evaluate": Action.EVALUATION_WRITE,
        "add_images_from_path": Action.SAMPLE_CREATE,
        "add_videos_from_path": Action.SAMPLE_CREATE,
        "add_mcaps_from_path": Action.SAMPLE_CREATE,
        "add_images": Action.SAMPLE_CREATE,
        "add_videos": Action.SAMPLE_CREATE,
        "embed_images": Action.EMBEDDING_WRITE,
        "embed_videos": Action.EMBEDDING_WRITE,
        "embed_annotations": Action.EMBEDDING_WRITE,
        "export_mcap_annotations": Action.EXPORT_WRITE,
    }
    assert all(name == definition.name for name, definition in job_registry.JOB_DEFINITIONS.items())


def test_get_job_definition(mocker: MockerFixture) -> None:
    def count(_job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
        return 0

    definition = JobDefinition(name="count", action=Action.OPERATOR_RUN, function=count)
    mocker.patch.dict(job_registry.JOB_DEFINITIONS, {"count": definition})

    assert job_registry.get_job_definition(job_name="count") == definition


def test_get_job_definition__unknown_job() -> None:
    with pytest.raises(ValueError, match=re.escape("Job 'unknown' does not exist.")):
        job_registry.get_job_definition(job_name="unknown")


def test_validate_job_input() -> None:
    job_input: JobInput = {"tags": ["a"]}

    validated = job_registry.validate_job_input(job_input=job_input)

    assert validated == job_input
    assert validated is not job_input
    assert validated["tags"] is not job_input["tags"]


@pytest.mark.parametrize(
    ("job_input", "message"),
    [
        ({"sample_id": uuid.uuid4()}, "input was not a valid JSON value"),
        ({"scores": [math.nan]}, "Input should be a finite number"),
        ({"score": math.inf}, "Input should be a finite number"),
    ],
)
def test_validate_job_input__not_json(job_input: Any, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        job_registry.validate_job_input(job_input=job_input)
