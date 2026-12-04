from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.models.evaluation_task import ObjectDetectionEvaluationConfig
from lightly_studio.services import evaluation_service
from tests.api.routes.api.evaluation import helpers


def test_get_evaluation_run_metrics(test_client: TestClient, db_session: Session) -> None:
    # The prediction of each image is the same box as the ground truth, so AP is 1.0.
    root = helpers.create_dataset_with_annotations(db_session=db_session, image_widths=(100, 200))
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(compute_average_precision=True),
    )

    response = test_client.get(
        f"/api/datasets/{root.dataset_id}/evaluation/runs/{result.evaluation_run_id}/metrics"
    )

    assert response.status_code == HTTP_STATUS_OK
    metrics = response.json()
    assert metrics["mean_average_precision"] == pytest.approx(1.0)
    assert metrics["mean_average_precision_by_iou_threshold"]["0.5"] == pytest.approx(1.0)
    assert [(c["label"], c["average_precision"]) for c in metrics["per_class"]] == [
        ("cat", pytest.approx(1.0))
    ]


def test_get_evaluation_run_metrics__without_average_precision(
    test_client: TestClient, db_session: Session
) -> None:
    root = helpers.create_dataset_with_annotations(db_session=db_session)
    result = evaluation_service.run_evaluation(
        session=db_session,
        collection=root,
        task_type=EvaluationTaskType.OBJECT_DETECTION,
        gt_annotation_source="gt",
        pred_annotation_source="pred",
        config=ObjectDetectionEvaluationConfig(),
    )

    response = test_client.get(
        f"/api/datasets/{root.dataset_id}/evaluation/runs/{result.evaluation_run_id}/metrics"
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["mean_average_precision"] is None


def test_get_evaluation_run_metrics__unknown_run(test_client: TestClient) -> None:
    response = test_client.get(f"/api/datasets/{uuid4()}/evaluation/runs/{uuid4()}/metrics")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
