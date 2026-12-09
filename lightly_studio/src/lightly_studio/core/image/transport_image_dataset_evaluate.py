"""Evaluation of an image dataset query through the active transport."""

from __future__ import annotations

from collections.abc import Callable
from functools import cached_property
from uuid import UUID

from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.database import db_manager
from lightly_studio.evaluation.image_dataset_evaluate import ImageDatasetEvaluate
from lightly_studio.models.evaluation_confusion_matrix import ConfusionMatrix
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.models.evaluation_run import EvaluationRunView, EvaluationTaskType
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView
from lightly_studio.models.evaluation_task import (
    ClassificationEvaluationConfig,
    EvaluationConfig,
    EvaluationResult,
    EvaluationTask,
    InstanceSegmentationEvaluationConfig,
    ObjectDetectionEvaluationConfig,
    SemanticSegmentationEvaluationConfig,
)
from lightly_studio.transport import active_transport


class TransportImageDatasetEvaluate:
    """Evaluates the samples of a query through the active transport.

    It has the task methods and the read methods of `ImageDatasetEvaluate`. A query that the
    transport cannot send is evaluated by an `ImageDatasetEvaluate` with the database session.
    The runs, confusion matrices, metrics and sample metrics are always read through the
    transport.

    Attributes:
        collection_id: The ID of the evaluated collection.
    """

    def __init__(self, collection_id: UUID, query: DatasetQuery) -> None:
        """Create the evaluation of the samples of a query."""
        self.collection_id = collection_id
        self._query = query

    @cached_property
    def sample_ids(self) -> set[UUID]:
        """The IDs of the samples to evaluate. The first read scans the dataset."""
        return set(self._query.iter_sample_ids())

    def object_detection(
        self,
        name: str,
        gt_annotation_source: str,
        pred_annotation_source: str,
        config: ObjectDetectionEvaluationConfig | None = None,
    ) -> EvaluationResult:
        """Create an object detection evaluation run. See `ImageDatasetEvaluate`."""
        return self._evaluate(
            task_type=EvaluationTaskType.OBJECT_DETECTION,
            name=name,
            gt_annotation_source=gt_annotation_source,
            pred_annotation_source=pred_annotation_source,
            config=config or ObjectDetectionEvaluationConfig(),
        )

    def classification(
        self,
        name: str,
        gt_annotation_source: str,
        pred_annotation_source: str,
        config: ClassificationEvaluationConfig | None = None,
    ) -> EvaluationResult:
        """Create a classification evaluation run. See `ImageDatasetEvaluate`."""
        return self._evaluate(
            task_type=EvaluationTaskType.CLASSIFICATION,
            name=name,
            gt_annotation_source=gt_annotation_source,
            pred_annotation_source=pred_annotation_source,
            config=config or ClassificationEvaluationConfig(),
        )

    def semantic_segmentation(
        self,
        name: str,
        gt_annotation_source: str,
        pred_annotation_source: str,
        config: SemanticSegmentationEvaluationConfig | None = None,
    ) -> EvaluationResult:
        """Create a semantic segmentation evaluation run. See `ImageDatasetEvaluate`."""
        return self._evaluate(
            task_type=EvaluationTaskType.SEMANTIC_SEGMENTATION,
            name=name,
            gt_annotation_source=gt_annotation_source,
            pred_annotation_source=pred_annotation_source,
            config=config or SemanticSegmentationEvaluationConfig(),
        )

    def instance_segmentation(
        self,
        name: str,
        gt_annotation_source: str,
        pred_annotation_source: str,
        config: InstanceSegmentationEvaluationConfig | None = None,
    ) -> EvaluationResult:
        """Create an instance segmentation evaluation run. See `ImageDatasetEvaluate`."""
        return self._evaluate(
            task_type=EvaluationTaskType.INSTANCE_SEGMENTATION,
            name=name,
            gt_annotation_source=gt_annotation_source,
            pred_annotation_source=pred_annotation_source,
            config=config or InstanceSegmentationEvaluationConfig(),
        )

    def list_runs(self) -> list[EvaluationRunView]:
        """List the evaluation runs of the dataset, newest first."""
        return active_transport.get_transport().compute.list_evaluation_runs(
            collection_id=self.collection_id
        )

    def confusion_matrix(self, run_id: UUID) -> ConfusionMatrix:
        """Return the confusion matrix of an evaluation run. See `ImageDatasetEvaluate`."""
        return active_transport.get_transport().compute.get_evaluation_confusion_matrix(
            collection_id=self.collection_id, run_id=run_id
        )

    def metrics(self, run_id: UUID) -> EvaluationMetrics:
        """Return the aggregate metrics of an evaluation run. See `ImageDatasetEvaluate`."""
        return active_transport.get_transport().compute.get_evaluation_metrics(
            collection_id=self.collection_id, run_id=run_id
        )

    def sample_metrics(self, run_id: UUID) -> list[EvaluationSampleMetricView]:
        """Return the metric values of each sample of an evaluation run."""
        return active_transport.get_transport().compute.get_evaluation_sample_metrics(
            collection_id=self.collection_id, run_id=run_id
        )

    def _evaluate(
        self,
        task_type: EvaluationTaskType,
        name: str,
        gt_annotation_source: str,
        pred_annotation_source: str,
        config: EvaluationConfig,
    ) -> EvaluationResult:
        """Evaluate through the transport, or with SQL if the transport cannot send the query.

        Raises:
            UnsupportedQueryError: If the transport is remote and cannot send the query.
        """
        request = self._query.build_evaluation_request()
        if request is None:
            sql_evaluate = ImageDatasetEvaluate(
                session=db_manager.persistent_session(),
                collection_id=self.collection_id,
                sample_ids=self.sample_ids,
            )
            # Each task method has the name of its task type.
            evaluate_locally: Callable[..., EvaluationResult] = getattr(
                sql_evaluate, task_type.value
            )
            return evaluate_locally(
                name=name,
                gt_annotation_source=gt_annotation_source,
                pred_annotation_source=pred_annotation_source,
                config=config,
            )
        task = EvaluationTask(
            task_type=task_type,
            name=name,
            gt_annotation_source=gt_annotation_source,
            pred_annotation_source=pred_annotation_source,
            config=config,
        )
        return active_transport.get_transport().compute.evaluate(
            collection_id=self._query.dataset.collection_id,
            request=request,
            limit=self._query.slice_limit,
            task=task,
        )
