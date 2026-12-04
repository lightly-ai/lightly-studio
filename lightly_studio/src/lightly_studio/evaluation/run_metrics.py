"""Aggregate metrics of a stored evaluation run."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.evaluation import aggregate_metrics, average_precision
from lightly_studio.models.evaluation_confusion_matrix import ConfusionMatrix
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.models.evaluation_run import EvaluationRunTable, EvaluationTaskType
from lightly_studio.resolvers import annotation_label_resolver, evaluation_class_metric_resolver


def compute_run_metrics(
    session: Session, run: EvaluationRunTable, matrix: ConfusionMatrix
) -> EvaluationMetrics:
    """Return the aggregate metrics of an evaluation run.

    Derives per-class and micro-averaged precision, recall, and F1 from the confusion
    matrix of the run, plus accuracy for classification runs. For object-detection runs
    created with ``compute_average_precision=True`` it also includes the per-class and
    mean average precision.

    Args:
        session: Database session.
        run: The evaluation run.
        matrix: The confusion matrix of the run.

    Returns:
        The aggregate metrics of the run.
    """
    metrics = aggregate_metrics.compute_aggregate_metrics_from_confusion_matrix(
        matrix=matrix,
        task_type=run.task_type,
    )
    if run.task_type != EvaluationTaskType.OBJECT_DETECTION:
        return metrics
    by_label = average_precision.by_label_and_threshold(
        class_metrics=evaluation_class_metric_resolver.get_all_by_evaluation_run_id(
            session=session, evaluation_run_id=run.id
        ),
        run_config=run.config_json,
    )
    # Resolve names at read time, so renamed labels keep their values and deleted
    # labels are skipped.
    labels = annotation_label_resolver.get_by_ids(session=session, ids=list(by_label))
    return average_precision.with_average_precision(
        metrics=metrics,
        by_class={
            label.annotation_label_name: by_label[label.annotation_label_id] for label in labels
        },
    )
