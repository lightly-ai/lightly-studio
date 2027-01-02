"""Aggregate metrics of several evaluation runs, for comparison."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.evaluation import run_metrics
from lightly_studio.models.evaluation_metrics import EvaluationRunMetricsView
from lightly_studio.models.evaluation_run import EvaluationRunTable
from lightly_studio.resolvers import evaluation_run_resolver


def get_runs_metrics(
    session: Session,
    dataset_id: UUID,
    evaluation_run_ids: Sequence[UUID],
) -> list[EvaluationRunMetricsView]:
    """Return the aggregate metrics of each run.

    Args:
        session: Database session.
        dataset_id: The dataset that all runs must belong to.
        evaluation_run_ids: The runs, in the order of the result.

    Returns:
        One view for each run, in the order of ``evaluation_run_ids``.

    Raises:
        NotFoundError: If a run does not exist in the dataset.
        EvaluationTaskTypeNotSupportedError: If a run has a task type without metrics.
    """
    runs = [
        _get_run(session=session, dataset_id=dataset_id, evaluation_run_id=run_id)
        for run_id in evaluation_run_ids
    ]
    return [
        EvaluationRunMetricsView(
            evaluation_run_id=run.id,
            metrics=run_metrics.compute_run_metrics(session=session, evaluation_run=run),
        )
        for run in runs
    ]


def _get_run(session: Session, dataset_id: UUID, evaluation_run_id: UUID) -> EvaluationRunTable:
    run = evaluation_run_resolver.get_by_id(session=session, evaluation_id=evaluation_run_id)
    if run is None or run.dataset_id != dataset_id:
        raise NotFoundError(f"Evaluation run {evaluation_run_id} not found in this dataset.")
    return run
