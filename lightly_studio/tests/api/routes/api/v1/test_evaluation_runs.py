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
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_NOT_IMPLEMENTED,
    HTTP_STATUS_OK,
)
from lightly_studio.jobs import job_runner
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import EvaluationRunCreate, EvaluationTaskType
from lightly_studio.resolvers import evaluation_run_resolver
from tests.api.dependencies import helpers
from tests.api.routes.api.evaluation import helpers as evaluation_helpers
from tests.helpers_resolvers import create_collection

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


def test_v1_list_evaluation_runs(test_client: TestClient, db_session: Session) -> None:
    collection_id, run_id = evaluation_helpers.create_object_detection_run(
        db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
    )

    response = test_client.get(f"/api/v1/collections/{collection_id}/evaluation_runs")

    assert response.status_code == HTTP_STATUS_OK
    assert [(run["id"], run["name"]) for run in response.json()] == [(str(run_id), "run")]


def test_v1_list_evaluation_runs__unknown_collection(test_client: TestClient) -> None:
    collection_id = uuid.uuid4()

    response = test_client.get(f"/api/v1/collections/{collection_id}/evaluation_runs")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Collection {collection_id} not found."}


def test_v1_get_evaluation_confusion_matrix(test_client: TestClient, db_session: Session) -> None:
    collection_id, run_id = evaluation_helpers.create_object_detection_run(
        db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
    )

    response = test_client.get(
        f"/api/v1/collections/{collection_id}/evaluation_runs/{run_id}/confusion_matrix"
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["row_labels"][0] == "cat"
    assert response.json()["counts"] == [[1, 0], [0, 0]]


def test_v1_get_evaluation_confusion_matrix__no_confusion_matrix(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id, run_id = _create_semantic_segmentation_run(session=db_session)

    response = test_client.get(
        f"/api/v1/collections/{collection_id}/evaluation_runs/{run_id}/confusion_matrix"
    )

    assert response.status_code == HTTP_STATUS_NOT_IMPLEMENTED
    assert response.json() == {
        "error": "Evaluation task type 'semantic_segmentation' has no confusion matrix."
    }


def test_v1_get_evaluation_metrics(test_client: TestClient, db_session: Session) -> None:
    collection_id, run_id = evaluation_helpers.create_object_detection_run(
        db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
    )

    response = test_client.get(
        f"/api/v1/collections/{collection_id}/evaluation_runs/{run_id}/metrics"
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["precision"] == 1.0
    assert response.json()["recall"] == 1.0


def test_v1_get_evaluation_metrics__no_confusion_matrix(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id, run_id = _create_semantic_segmentation_run(session=db_session)

    response = test_client.get(
        f"/api/v1/collections/{collection_id}/evaluation_runs/{run_id}/metrics"
    )

    assert response.status_code == HTTP_STATUS_NOT_IMPLEMENTED
    assert response.json() == {
        "error": "Evaluation task type 'semantic_segmentation' has no confusion matrix."
    }


def test_v1_get_evaluation_sample_metrics(test_client: TestClient, db_session: Session) -> None:
    collection_id, run_id = evaluation_helpers.create_object_detection_run(
        db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
    )

    response = test_client.get(
        f"/api/v1/collections/{collection_id}/evaluation_runs/{run_id}/sample_metrics"
    )

    assert response.status_code == HTTP_STATUS_OK
    assert [(metric["metric_name"], metric["value"]) for metric in response.json()] == [
        ("fn", 0.0),
        ("fp", 0.0),
        ("tp", 1.0),
    ]


def test_v1_get_evaluation_sample_metrics__unknown_run(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id, _ = evaluation_helpers.create_object_detection_run(
        db_session=db_session, image_widths=(10,), run_name="run", label_name="cat"
    )
    run_id = uuid.uuid4()

    response = test_client.get(
        f"/api/v1/collections/{collection_id}/evaluation_runs/{run_id}/sample_metrics"
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Evaluation run {run_id} not found in this dataset."}


def _create_semantic_segmentation_run(session: Session) -> tuple[uuid.UUID, uuid.UUID]:
    collection = create_collection(session=session)
    gt_source = create_collection(
        session=session,
        parent_collection_id=collection.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    pred_source = create_collection(
        session=session,
        parent_collection_id=collection.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    run = evaluation_run_resolver.create(
        session=session,
        evaluation_run_input=EvaluationRunCreate(
            name="run",
            gt_annotation_collection_id=gt_source.collection_id,
            pred_annotation_collection_id=pred_source.collection_id,
            dataset_id=collection.dataset_id,
            task_type=EvaluationTaskType.SEMANTIC_SEGMENTATION,
        ),
    )
    return collection.collection_id, run.id
