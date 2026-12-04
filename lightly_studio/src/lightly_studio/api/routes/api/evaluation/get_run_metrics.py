"""Route to get the aggregate metrics of an evaluation run."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path

from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.evaluation import run_metrics
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.resolvers import (
    evaluation_annotation_metric_resolver,
    evaluation_run_resolver,
)

get_run_metrics_router = APIRouter()


@get_run_metrics_router.get(
    "/evaluation/runs/{evaluation_run_id}/metrics",
    response_model=EvaluationMetrics,
)
def get_evaluation_run_metrics(
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    evaluation_run_id: Annotated[UUID, Path(title="Evaluation Run ID")],
) -> EvaluationMetrics:
    """Get the aggregate metrics of an evaluation run.

    The metrics include precision, recall, and F1, and for object-detection runs with
    average precision also the mean average precision (mAP).

    Raises:
        NotFoundError: If the evaluation run is not in the dataset.
        ValueError: If the task type of the run has no aggregate metrics.
    """
    run = evaluation_run_resolver.get_by_id(session=session, evaluation_id=evaluation_run_id)
    if run is None or run.dataset_id != dataset_id:
        raise NotFoundError(f"Evaluation run {evaluation_run_id} not found in this dataset.")
    if not evaluation_annotation_metric_resolver.supports_confusion_matrix(run.task_type):
        raise ValueError(f"Evaluation task type '{run.task_type.value}' has no aggregate metrics.")
    matrix = evaluation_annotation_metric_resolver.get_confusion_matrix(
        session=session, evaluation_run_id=evaluation_run_id
    )
    return run_metrics.compute_run_metrics(session=session, run=run, matrix=matrix)
