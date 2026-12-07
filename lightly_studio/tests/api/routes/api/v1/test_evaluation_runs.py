from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_ACCEPTED,
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
)
from lightly_studio.jobs import job_runner
from tests.api.dependencies import helpers
from tests.api.routes.api.evaluation import helpers as evaluation_helpers

_TASK = {
    "task_type": "object_detection",
    "name": "run",
    "gt_annotation_source": "gt",
    "pred_annotation_source": "pred",
    "config": {"iou_threshold": 0.5, "classwise": True, "compute_average_precision": False},
}


def test_v1_create_evaluation_run(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = evaluation_helpers.create_dataset_with_annotations(
        db_session=db_session
    ).collection_id
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/evaluation_runs",
        json={"request": {"offset": 2}, "limit": 10, "task": _TASK},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once()
    assert runner.submit.call_args.kwargs["job_name"] == "evaluate"
    job_input = runner.submit.call_args.kwargs["job_input"]
    assert job_input["collection_id"] == str(collection_id)
    assert job_input["request"]["offset"] == 2
    assert job_input["limit"] == 10
    assert job_input["task"] == _TASK


def test_v1_create_evaluation_run__unknown_annotation_source(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = evaluation_helpers.create_dataset_with_annotations(
        db_session=db_session
    ).collection_id
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/evaluation_runs",
        json={"request": {}, "task": {**_TASK, "pred_annotation_source": "unknown"}},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Annotation source 'unknown' not found."}
    runner.submit.assert_not_called()


def test_v1_create_evaluation_run__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(f"/api/v1/collections/{uuid.uuid4()}/evaluation_runs", json={})

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'evaluation.write' is not allowed."}
