from __future__ import annotations

import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue

from lightly_studio.api.app import app
from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner
from lightly_studio.jobs.job_registry import ProgressCallback


@pytest.fixture
def runner() -> Generator[InProcessJobRunner, None, None]:
    runner = InProcessJobRunner()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    yield runner
    runner.shutdown()
    app.dependency_overrides.pop(job_runner.get_job_runner, None)


def test_v1_read_job(test_client: TestClient, runner: InProcessJobRunner) -> None:
    def count_items(report_progress: ProgressCallback) -> JsonValue:
        report_progress(current=2, total=2)
        return {"count": 2}

    job_id = runner.submit(job_function=count_items)
    runner.shutdown()

    response = test_client.get(f"/api/v1/jobs/{job_id}")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "job_id": str(job_id),
        "status": "succeeded",
        "progress_current": 2,
        "progress_total": 2,
        "result": {"count": 2},
        "error": None,
    }


def test_v1_read_job__failed_job(test_client: TestClient, runner: InProcessJobRunner) -> None:
    def fail(_report_progress: ProgressCallback) -> None:
        raise ValueError("The file is missing.")

    job_id = runner.submit(job_function=fail)
    runner.shutdown()

    response = test_client.get(f"/api/v1/jobs/{job_id}")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["status"] == "failed"
    assert response.json()["error"] == "ValueError: The file is missing."


@pytest.mark.usefixtures("runner")
def test_v1_read_job__unknown_job(test_client: TestClient) -> None:
    job_id = uuid.uuid4()

    response = test_client.get(f"/api/v1/jobs/{job_id}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Job {job_id} does not exist."}
