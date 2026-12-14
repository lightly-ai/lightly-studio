"""Recompute an existing evaluation run in-place."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from sqlmodel import Session

from lightly_studio.evaluation import (
    average_precision,
    classification_metric,
    evaluation_data,
    instance_segmentation_metric,
    semantic_segmentation_metric,
    validators,
)
from lightly_studio.evaluation.evaluation_data import EvaluationData
from lightly_studio.evaluation.image_dataset_evaluate import (
    ClassificationEvaluationConfig,
    EvaluationResult,
    InstanceSegmentationEvaluationConfig,
    ObjectDetectionEvaluationConfig,
    SemanticSegmentationEvaluationConfig,
)
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.evaluation_run import EvaluationRunTable, EvaluationTaskType
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_resolver,
    evaluation_annotation_metric_resolver,
    evaluation_class_metric_resolver,
    evaluation_run_resolver,
    evaluation_sample_metric_resolver,
    image_resolver,
)
from lightly_studio.resolvers.image_filter import ImageFilter

logger = logging.getLogger(__name__)


def recompute_evaluation_run(
    session: Session,
    *,
    run: EvaluationRunTable,
    config_json: dict[str, Any] | None = None,
) -> EvaluationResult:
    """Re-run an evaluation in-place, replacing its metrics.

    Deletes the run's existing ``EvaluationAnnotationMetric``,
    ``EvaluationSampleMetric``, and ``EvaluationClassMetric`` rows, re-runs
    evaluation using the run's stored ``task_type``, ``config_json``,
    ``gt_annotation_collection_id``, and ``pred_annotation_collection_id``,
    persists fresh metrics, and resets
    ``stale_since`` to ``None``. The run ID and ``created_at`` are preserved.

    Args:
        session: Database session.
        run: The evaluation run to recompute.
        config_json: Optional replacement parameters, saved only if the rerun succeeds.

    Returns:
        Summary of the recomputed run, including its ID and input counts.
    """
    try:
        # Batch writers may commit. This session only flushes their changes into
        # the outer transaction, allowing rollback after a later batch fails.
        with Session(bind=session.connection(), join_transaction_mode="rollback_only") as work:
            # Load current state so an older caller cannot overwrite a newer stale marker.
            target = work.get(EvaluationRunTable, run.id)
            if target is None:
                raise ValueError("Evaluation run no longer exists.")
            if config_json is not None:
                target.config_json = config_json
            result = _recompute_evaluation_run(session=work, run=target)
        session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            logger.exception("Rollback failed after evaluation rerun error")
        raise
    return result


def _recompute_evaluation_run(session: Session, run: EvaluationRunTable) -> EvaluationResult:
    observed_stale_since = run.stale_since
    data = _fetch_annotations_for_run(session=session, run=run)
    evaluation_annotation_metric_resolver.delete_by_evaluation_run_id(
        session=session, evaluation_run_id=run.id
    )
    evaluation_sample_metric_resolver.delete_by_evaluation_run_id(
        session=session, evaluation_run_id=run.id
    )
    evaluation_class_metric_resolver.delete_by_evaluation_run_id(
        session=session, evaluation_run_id=run.id
    )
    _persist_metrics(session=session, run=run, data=data)
    evaluation_run_resolver.clear_stale_since(
        session=session,
        evaluation_run_id=run.id,
        expected_stale_since=observed_stale_since,
    )
    return evaluation_data.to_evaluation_result(data=data)


def _fetch_annotations_for_run(session: Session, run: EvaluationRunTable) -> EvaluationData:
    """Fetch coverage and annotations from the run's stored collection IDs."""
    # TODO(Michal, 11/2026): Validate the annotation types as a new run does. Recompute
    # skips annotations of other types without an error, for example polygons.
    annotation_type = validators.get_annotation_type_for_task(run.task_type)
    gt_covered = set(
        annotation_collection_coverage_resolver.list_by_collection_id(
            session=session,
            annotation_collection_id=run.gt_annotation_collection_id,
        )
    )
    pred_covered = set(
        annotation_collection_coverage_resolver.list_by_collection_id(
            session=session,
            annotation_collection_id=run.pred_annotation_collection_id,
        )
    )
    selected_sample_ids = gt_covered & pred_covered
    if run.sample_scope_json is not None:
        selected_sample_ids &= _scoped_sample_ids(session=session, scope=run.sample_scope_json)
        if not selected_sample_ids:
            # An empty rerun would replace the results without a warning.
            raise ValueError(
                "The image scope of the run selects no images. Its tags may have been deleted."
            )
    gt_annotations = annotation_resolver.get_all_by_collection_id_and_parent_sample_ids(
        session=session,
        parent_sample_ids=list(selected_sample_ids),
        annotation_collection_id=run.gt_annotation_collection_id,
        annotation_type=annotation_type,
    )
    pred_annotations = annotation_resolver.get_all_by_collection_id_and_parent_sample_ids(
        session=session,
        parent_sample_ids=list(selected_sample_ids),
        annotation_collection_id=run.pred_annotation_collection_id,
        annotation_type=annotation_type,
    )
    return EvaluationData(
        evaluation_run_id=run.id,
        selected_sample_ids=selected_sample_ids,
        gt_per_sample=_group_by_parent_sample_id(gt_annotations),
        pred_per_sample=_group_by_parent_sample_id(pred_annotations),
    )


def _scoped_sample_ids(session: Session, scope: dict[str, Any]) -> set[UUID]:
    """Resolve the images that the stored scope of a run selects."""
    return image_resolver.get_sample_ids(
        session=session,
        collection_id=UUID(scope["collection_id"]),
        filters=ImageFilter.model_validate(scope["filter"]),
    )


def _persist_metrics(session: Session, run: EvaluationRunTable, data: EvaluationData) -> None:
    """Compute and persist fresh metrics for the run's task type."""
    if run.task_type == EvaluationTaskType.OBJECT_DETECTION:
        config = ObjectDetectionEvaluationConfig.model_validate(run.config_json)
        average_precision.create_and_persist_object_detection_metrics(
            session=session,
            data=data,
            iou_threshold=config.iou_threshold,
            classwise=config.classwise,
            compute_average_precision=config.compute_average_precision,
        )
    elif run.task_type == EvaluationTaskType.CLASSIFICATION:
        ClassificationEvaluationConfig.model_validate(run.config_json)
        classification_metric.create_and_persist_classification_metrics_per_sample(
            session=session,
            data=data,
        )
    elif run.task_type == EvaluationTaskType.INSTANCE_SEGMENTATION:
        instance_config = InstanceSegmentationEvaluationConfig.model_validate(run.config_json)
        instance_segmentation_metric.create_and_persist_instance_segmentation_metrics_per_sample(
            session=session,
            data=data,
            iou_threshold=instance_config.iou_threshold,
            classwise=instance_config.classwise,
        )
    elif run.task_type == EvaluationTaskType.SEMANTIC_SEGMENTATION:
        SemanticSegmentationEvaluationConfig.model_validate(run.config_json)
        semantic_segmentation_metric.create_and_persist_semantic_segmentation_metrics_per_sample(
            session=session,
            data=data,
        )
    else:
        raise ValueError(f"Unsupported evaluation task type: {run.task_type!r}")


def _group_by_parent_sample_id(
    annotations: list[AnnotationBaseTable],
) -> dict[UUID, list[AnnotationBaseTable]]:
    """Group annotation rows by their parent image sample id."""
    grouped: dict[UUID, list[AnnotationBaseTable]] = {}
    for annotation in annotations:
        grouped.setdefault(annotation.parent_sample_id, []).append(annotation)
    return grouped
