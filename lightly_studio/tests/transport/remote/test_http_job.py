from __future__ import annotations

import re
import threading
import time
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue
from pytest_mock import MockerFixture

from lightly_studio.api.app import app
from lightly_studio.errors import NotFoundError, QueryExprError
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.transport.remote.http_job import Job, JobFailedError
from tests.jobs import helpers

_EVENT_TIMEOUT_SECONDS = 10.0


@pytest.fixture
def runner() -> Generator[InProcessJobRunner, None, None]:
    runner = InProcessJobRunner()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    yield runner
    runner.shutdown()
    app.dependency_overrides.pop(job_runner.get_job_runner, None)


class TestJob:
    def test_wait(
        self, runner: InProcessJobRunner, capsys: pytest.CaptureFixture[str], mocker: MockerFixture
    ) -> None:
        item_count = 3

        def count_items(_job_input: JobInput, report_progress: ProgressCallback) -> JsonValue:
            report_progress(current=item_count, total=item_count)
            return {"count": item_count}

        job_name = helpers.register_job(mocker=mocker, job_name="count_items", function=count_items)
        job_id = runner.submit(job_name=job_name, job_input={})
        job = Job(client=TestClient(app), job_id=job_id, poll_interval_seconds=0.0)

        assert job.wait() == {"count": item_count}
        assert f"{item_count}/{item_count}" in capsys.readouterr().err

    def test_wait__job_without_progress(
        self, runner: InProcessJobRunner, capsys: pytest.CaptureFixture[str], mocker: MockerFixture
    ) -> None:
        def no_progress(_job_input: JobInput, _report_progress: ProgressCallback) -> None:
            pass

        job_name = helpers.register_job(mocker=mocker, job_name="no_progress", function=no_progress)
        job_id = runner.submit(job_name=job_name, job_input={})
        job = Job(client=TestClient(app), job_id=job_id, poll_interval_seconds=0.0)

        job.wait()
        assert re.search(r"Job: \d{2}:\d{2}$", capsys.readouterr().err.strip().splitlines()[-1])

    def test_wait__polls_until_job_ends(
        self, runner: InProcessJobRunner, mocker: MockerFixture
    ) -> None:
        release_job = threading.Event()
        poll_interval_seconds = 0.5

        def block(_job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
            release_job.wait(timeout=_EVENT_TIMEOUT_SECONDS)
            return "done"

        # The first poll sees the job before it ends, because only the sleep releases the job.
        sleep = mocker.patch.object(time, "sleep", side_effect=lambda _: release_job.set())
        job_name = helpers.register_job(mocker=mocker, job_name="block", function=block)
        job_id = runner.submit(job_name=job_name, job_input={})
        job = Job(
            client=TestClient(app), job_id=job_id, poll_interval_seconds=poll_interval_seconds
        )

        assert job.wait() == "done"
        sleep.assert_called_with(poll_interval_seconds)

    def test_wait__failed_job(self, runner: InProcessJobRunner, mocker: MockerFixture) -> None:
        def fail(_job_input: JobInput, _report_progress: ProgressCallback) -> None:
            raise RuntimeError("The disk is full.")

        job_name = helpers.register_job(mocker=mocker, job_name="fail", function=fail)
        job_id = runner.submit(job_name=job_name, job_input={})
        job = Job(client=TestClient(app), job_id=job_id, poll_interval_seconds=0.0)

        with pytest.raises(JobFailedError, match=r"^RuntimeError: The disk is full\.$"):
            job.wait()

    @pytest.mark.parametrize(
        ("error", "message"),
        [
            (ValueError("The file is missing."), r"^ValueError: The file is missing\.$"),
            (QueryExprError("Unknown field."), r"^QueryExprError: Unknown field\.$"),
        ],
    )
    def test_wait__invalid_input(
        self, runner: InProcessJobRunner, error: Exception, message: str, mocker: MockerFixture
    ) -> None:
        def fail(_job_input: JobInput, _report_progress: ProgressCallback) -> None:
            raise error

        job_name = helpers.register_job(mocker=mocker, job_name="fail", function=fail)
        job_id = runner.submit(job_name=job_name, job_input={})
        job = Job(client=TestClient(app), job_id=job_id, poll_interval_seconds=0.0)

        with pytest.raises(ValueError, match=message):
            job.wait()

    @pytest.mark.usefixtures("runner")
    def test_wait__unknown_job(self) -> None:
        job_id = uuid.uuid4()
        job = Job(client=TestClient(app), job_id=job_id, poll_interval_seconds=0.0)

        with pytest.raises(NotFoundError, match=rf"^Job {job_id} does not exist\.$"):
            job.wait()
