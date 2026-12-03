from __future__ import annotations

import math
import threading
import uuid
from collections.abc import Generator
from typing import Any

import pytest
from pydantic import JsonValue

from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner, ProgressCallback
from lightly_studio.models.job import JobStatus, JobView

_EVENT_TIMEOUT_SECONDS = 10.0


@pytest.fixture
def runner() -> Generator[InProcessJobRunner, None, None]:
    runner = InProcessJobRunner()
    yield runner
    runner.shutdown()


class TestInProcessJobRunner:
    def test_submit(self, runner: InProcessJobRunner) -> None:
        def count_items(report_progress: ProgressCallback) -> int:
            report_progress(current=3, total=3)
            return 3

        job_id = runner.submit(job_function=count_items)
        runner.shutdown()

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id,
            status=JobStatus.SUCCEEDED,
            progress_current=3,
            progress_total=3,
            result=3,
        )

    @pytest.mark.parametrize("error", [ValueError("No file."), SystemExit("No file.")])
    def test_submit__failed_job(self, runner: InProcessJobRunner, error: BaseException) -> None:
        def fail(report_progress: ProgressCallback) -> None:
            report_progress(current=1, total=2)
            raise error

        job_id = runner.submit(job_function=fail)
        runner.shutdown()

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id,
            status=JobStatus.FAILED,
            progress_current=1,
            progress_total=2,
            error=f"{type(error).__name__}: No file.",
        )

    @pytest.mark.parametrize(
        ("result", "error"),
        [
            ({"sample_id": uuid.uuid4()}, "input was not a valid JSON value"),
            ({"scores": [math.nan]}, "Input should be a finite number"),
            (math.inf, "Input should be a finite number"),
        ],
    )
    def test_submit__result_is_not_json(
        self, runner: InProcessJobRunner, result: Any, error: str
    ) -> None:
        def return_result(_report_progress: ProgressCallback) -> Any:
            return result

        job_id = runner.submit(job_function=return_result)
        runner.shutdown()

        job = runner.get(job_id=job_id)
        assert job is not None
        assert job.status == JobStatus.FAILED
        assert error in str(job.error)

    def test_submit__runs_one_job_at_a_time(self, runner: InProcessJobRunner) -> None:
        first_started = threading.Event()
        release_first = threading.Event()
        finished_jobs: list[str] = []

        def first(_report_progress: ProgressCallback) -> str:
            first_started.set()
            release_first.wait(timeout=_EVENT_TIMEOUT_SECONDS)
            finished_jobs.append("first")
            return "first"

        def second(_report_progress: ProgressCallback) -> str:
            finished_jobs.append("second")
            return "second"

        first_id = runner.submit(job_function=first)
        try:
            assert first_started.wait(timeout=_EVENT_TIMEOUT_SECONDS)
            second_id = runner.submit(job_function=second)
            first_job = runner.get(job_id=first_id)
            second_job = runner.get(job_id=second_id)
        finally:
            release_first.set()
        runner.shutdown()

        assert first_job == JobView(job_id=first_id, status=JobStatus.RUNNING)
        assert second_job == JobView(job_id=second_id, status=JobStatus.QUEUED)
        assert runner.get(job_id=first_id) == JobView(
            job_id=first_id, status=JobStatus.SUCCEEDED, result="first"
        )
        assert runner.get(job_id=second_id) == JobView(
            job_id=second_id, status=JobStatus.SUCCEEDED, result="second"
        )
        assert finished_jobs == ["first", "second"]

    def test_get__returns_a_copy(self, runner: InProcessJobRunner) -> None:
        def list_items(_report_progress: ProgressCallback) -> JsonValue:
            return {"items": [1]}

        job_id = runner.submit(job_function=list_items)
        runner.shutdown()
        job = runner.get(job_id=job_id)
        assert job is not None
        assert isinstance(job.result, dict)
        assert isinstance(job.result["items"], list)
        job.result["items"][0] = 9

        assert runner.get(job_id=job_id) == JobView(
            job_id=job_id, status=JobStatus.SUCCEEDED, result={"items": [1]}
        )

    def test_get__unknown_job(self, runner: InProcessJobRunner) -> None:
        assert runner.get(job_id=uuid.uuid4()) is None
