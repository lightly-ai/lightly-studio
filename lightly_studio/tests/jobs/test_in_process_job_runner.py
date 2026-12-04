from __future__ import annotations

import math
import threading
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue
from pytest_mock import MockerFixture

from lightly_studio.api.app import app
from lightly_studio.api.routes.api.status import HTTP_STATUS_OK
from lightly_studio.database import db_manager
from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner
from lightly_studio.jobs.job_function import ProgressCallback
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.dataset import DatasetTable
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

    @pytest.mark.usefixtures("_db_engine")  # Its teardown deletes the rows on Postgres.
    def test_submit__job_writes_while_gui_reads(
        self,
        runner: InProcessJobRunner,
        tmp_path: Path,
        postgres_url: str | None,
        mocker: MockerFixture,
    ) -> None:
        # The test engine has one connection, but the job and the request need two.
        engine = DatabaseEngine(
            engine_url=postgres_url or f"duckdb:///{tmp_path / 'jobs.db'}", single_threaded=False
        )
        mocker.patch.object(db_manager, "get_engine", return_value=engine)
        job_wrote = threading.Event()
        gui_read_done = threading.Event()

        def write_collection(_report_progress: ProgressCallback) -> None:
            with db_manager.session() as session:
                dataset = DatasetTable()
                session.add(dataset)
                session.flush()
                collection = CollectionTable(
                    name="job", sample_type=SampleType.IMAGE, dataset_id=dataset.dataset_id
                )
                session.add(collection)
                session.flush()
                job_wrote.set()
                if not gui_read_done.wait(timeout=_EVENT_TIMEOUT_SECONDS):
                    raise TimeoutError(
                        "The GUI read did not finish while the job held the write open."
                    )

        client = TestClient(app)
        try:
            job_id = runner.submit(job_function=write_collection)
            try:
                assert job_wrote.wait(timeout=_EVENT_TIMEOUT_SECONDS)
                read_during_write = client.get("/api/v1/collections")
            finally:
                gui_read_done.set()
            runner.shutdown()
            read_after_write = client.get("/api/v1/collections")
        finally:
            runner.shutdown()
            engine.close()

        assert runner.get(job_id=job_id) == JobView(job_id=job_id, status=JobStatus.SUCCEEDED)
        assert read_during_write.status_code == HTTP_STATUS_OK
        assert read_during_write.json() == []
        assert [collection["name"] for collection in read_after_write.json()] == ["job"]

    def test_get__unknown_job(self, runner: InProcessJobRunner) -> None:
        assert runner.get(job_id=uuid.uuid4()) is None
