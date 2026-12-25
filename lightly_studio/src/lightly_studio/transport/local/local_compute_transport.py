"""Compute transport that calls the services in the same process."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.evaluation.image_dataset_evaluate import ImageDatasetEvaluate
from lightly_studio.models.evaluation_confusion_matrix import ConfusionMatrix
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.models.evaluation_run import EvaluationRunView
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView
from lightly_studio.models.evaluation_task import EvaluationResult, EvaluationTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.models.validation_report import ValidationReport
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import SamplingConfig
from lightly_studio.services import (
    compute_metadata_service,
    evaluation_service,
    sampling_service,
    validation_service,
)


class LocalComputeTransport:
    """Implements `ComputeTransport` with the persistent database session."""

    def compute_typicality(
        self, collection_id: UUID, embedding_model_name: str | None, metadata_name: str
    ) -> None:
        """Compute the typicality of each sample and store it as metadata."""
        compute_metadata_service.compute_typicality_metadata(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            embedding_model_name=embedding_model_name,
            metadata_name=metadata_name,
        )

    def compute_similarity(
        self,
        collection_id: UUID,
        query_tag_name: str,
        embedding_model_name: str | None,
        metadata_name: str | None,
    ) -> str:
        """Compute the similarity of each sample to the tagged samples and store it as metadata."""
        session = db_manager.persistent_session()
        return compute_metadata_service.compute_similarity_metadata(
            session=session,
            collection_id=collection_id,
            query_tag_id=compute_metadata_service.get_query_tag_id(
                session=session, collection_id=collection_id, query_tag_name=query_tag_name
            ),
            embedding_model_name=embedding_model_name,
            metadata_name=metadata_name,
        )

    def sampling(
        self, config: SamplingConfig, request: SampleQueryRequest, limit: int | None
    ) -> None:
        """Sample from the matching samples and tag the result with the tag of `config`.

        Raises:
            ValueError: If the collection does not exist, or its samples are not images, videos,
                video frames or groups.
        """
        sampling_service.sample_from_query(
            session=db_manager.persistent_session(), config=config, request=request, limit=limit
        )

    def sampling_by_ids(self, config: SamplingConfig, sample_ids: Sequence[UUID]) -> None:
        """Sample from samples by ID and tag the result with the tag of `config`."""
        sampling_via_db.sampling_via_database(
            session=db_manager.persistent_session(),
            config=config,
            input_sample_ids=list(sample_ids),
        )

    def evaluate(
        self,
        collection_id: UUID,
        request: SampleQueryRequest,
        limit: int | None,
        task: EvaluationTask,
    ) -> EvaluationResult:
        """Create an evaluation run on the matching image samples and store its metrics.

        Raises:
            ValueError: If the collection is not an image collection, or an annotation source
                is not valid for the task.
            QueryExprError: If the filter or the sort uses an unknown field.
        """
        return evaluation_service.evaluate_matching_images(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            request=request,
            limit=limit,
            task=task,
        )

    def validate_annotations(
        self,
        collection_id: UUID,
        request: SampleQueryRequest,
        limit: int | None,
        annotation_source: str,
    ) -> ValidationReport:
        """Check the object-detection annotations of the matching image samples.

        Raises:
            ValueError: If the collection is not an image collection, or the annotation source
                is not valid.
            QueryExprError: If the filter or the sort uses an unknown field.
        """
        return validation_service.validate_matching_images(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            request=request,
            limit=limit,
            annotation_source=annotation_source,
        )

    def list_evaluation_runs(self, collection_id: UUID) -> list[EvaluationRunView]:
        """List the evaluation runs of the dataset of a collection, newest first."""
        return _dataset_evaluation(collection_id=collection_id).list_runs()

    def get_evaluation_confusion_matrix(self, collection_id: UUID, run_id: UUID) -> ConfusionMatrix:
        """Get the confusion matrix of an evaluation run of the dataset of a collection."""
        return _dataset_evaluation(collection_id=collection_id).confusion_matrix(run_id=run_id)

    def get_evaluation_metrics(self, collection_id: UUID, run_id: UUID) -> EvaluationMetrics:
        """Get the aggregate metrics of an evaluation run of the dataset of a collection."""
        return _dataset_evaluation(collection_id=collection_id).metrics(run_id=run_id)

    def get_evaluation_sample_metrics(
        self, collection_id: UUID, run_id: UUID
    ) -> list[EvaluationSampleMetricView]:
        """Get the per-sample metrics of an evaluation run of the dataset of a collection."""
        return _dataset_evaluation(collection_id=collection_id).sample_metrics(run_id=run_id)


def _dataset_evaluation(collection_id: UUID) -> ImageDatasetEvaluate:
    return evaluation_service.get_dataset_evaluation(
        session=db_manager.persistent_session(), collection_id=collection_id
    )
