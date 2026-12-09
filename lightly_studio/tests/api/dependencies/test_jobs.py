from __future__ import annotations

import uuid

import pytest
from pydantic import BaseModel
from pytest_mock import MockerFixture

from lightly_studio.api.dependencies import jobs
from lightly_studio.api.dependencies.identity import LOCAL_USER
from lightly_studio.errors import ForbiddenError
from lightly_studio.models.job import JobStartedView
from tests.api.dependencies import helpers


class _Body(BaseModel):
    name: str


def test_require_job_action() -> None:
    check_action = jobs.require_job_action(job_name="compute_typicality")

    with pytest.raises(ForbiddenError, match=r"^The action 'metadata.write' is not allowed\.$"):
        check_action(LOCAL_USER, helpers.get_deny_all_policy())


def test_require_job_action__unknown_job() -> None:
    with pytest.raises(ValueError, match=r"^Job 'unknown' does not exist\.$"):
        jobs.require_job_action(job_name="unknown")


def test_start_job(mocker: MockerFixture) -> None:
    collection_id = uuid.uuid4()
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id

    started = jobs.start_job(
        runner=runner, job_name="my_job", collection_id=collection_id, body=_Body(name="a")
    )

    assert started == JobStartedView(job_id=job_id)
    runner.submit.assert_called_once_with(
        job_name="my_job", job_input={"name": "a", "collection_id": str(collection_id)}
    )
