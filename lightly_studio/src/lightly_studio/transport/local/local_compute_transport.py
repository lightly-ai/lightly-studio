"""Compute transport that calls the services in the same process."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any
from uuid import UUID

from tqdm import tqdm

from lightly_studio.database import db_manager
from lightly_studio.evaluation.image_dataset_evaluate import ImageDatasetEvaluate
from lightly_studio.models.auto_label import AutoLabelResult, Labeler
from lightly_studio.models.auto_label_request import AutoLabelRequest
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_confusion_matrix import ConfusionMatrix
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.models.evaluation_run import EvaluationRunView
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView
from lightly_studio.models.evaluation_task import EvaluationResult, EvaluationTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import collection_resolver, tag_resolver
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import SamplingConfig
from lightly_studio.services import auto_label_service, compute_metadata_service
from lightly_studio.services.sample_services import sample_query_service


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
        query_tag = tag_resolver.get_by_name(
            session=session, tag_name=query_tag_name, collection_id=collection_id
        )
        if query_tag is None:
            raise ValueError("Query tag not found")
        return compute_metadata_service.compute_similarity_metadata(
            session=session,
            collection_id=collection_id,
            query_tag_id=query_tag.tag_id,
            embedding_model_name=embedding_model_name,
            metadata_name=metadata_name,
        )

    def sampling(
        self, config: SamplingConfig, request: SampleQueryRequest, limit: int | None
    ) -> None:
        """Sample from the matching image samples and tag the result with the tag of `config`.

        Raises:
            ValueError: If the collection is not an image collection.
        """
        session = db_manager.persistent_session()
        collection = collection_resolver.get_by_id(
            session=session, collection_id=config.collection_id
        )
        if collection is None or collection.sample_type != SampleType.IMAGE:
            raise ValueError(f"Collection {config.collection_id} is not an image collection.")
        input_sample_ids = sample_query_service.get_sample_ids(
            session=session,
            collection_id=config.collection_id,
            sample_type=SampleType.IMAGE,
            request=request,
            limit=limit,
        )
        sampling_via_db.sampling_via_database(
            session=session, config=config, input_sample_ids=input_sample_ids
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
        session = db_manager.persistent_session()
        collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
        if collection is None or collection.sample_type != SampleType.IMAGE:
            raise ValueError(f"Collection {collection_id} is not an image collection.")
        root = collection_resolver.get_root_collection(session=session, collection_id=collection_id)
        evaluation = ImageDatasetEvaluate(
            session=session,
            collection_id=root.collection_id,
            sample_ids=sample_query_service.get_sample_ids(
                session=session,
                collection_id=collection_id,
                sample_type=SampleType.IMAGE,
                request=request,
                limit=limit,
            ),
        )
        # Each task method has the name of its task type.
        evaluate_task: Callable[..., EvaluationResult] = getattr(evaluation, task.task_type.value)
        return evaluate_task(
            name=task.name,
            gt_annotation_source=task.gt_annotation_source,
            pred_annotation_source=task.pred_annotation_source,
            config=task.config,
        )

    def list_evaluation_runs(self, collection_id: UUID) -> list[EvaluationRunView]:
        """List the evaluation runs of the dataset of a collection, newest first."""
        return _evaluation_of_dataset(collection_id=collection_id).list_runs()

    def get_evaluation_confusion_matrix(self, collection_id: UUID, run_id: UUID) -> ConfusionMatrix:
        """Get the confusion matrix of an evaluation run of the dataset of a collection."""
        return _evaluation_of_dataset(collection_id=collection_id).confusion_matrix(run_id=run_id)

    def get_evaluation_metrics(self, collection_id: UUID, run_id: UUID) -> EvaluationMetrics:
        """Get the aggregate metrics of an evaluation run of the dataset of a collection."""
        return _evaluation_of_dataset(collection_id=collection_id).metrics(run_id=run_id)

    def get_evaluation_sample_metrics(
        self, collection_id: UUID, run_id: UUID
    ) -> list[EvaluationSampleMetricView]:
        """Get the per-sample metrics of an evaluation run of the dataset of a collection."""
        return _evaluation_of_dataset(collection_id=collection_id).sample_metrics(run_id=run_id)

    def auto_label(
        self,
        collection_id: UUID,
        labeler: Labeler,
        annotation_source: str,
        sample_ids: Sequence[UUID] | None,
        relabel: bool,
    ) -> AutoLabelResult:
        """Label the samples in this process and show the progress."""
        request = AutoLabelRequest(
            collection_id=collection_id,
            context_filter=None
            if sample_ids is None
            else SampleFilter(sample_ids=list(sample_ids)),
            annotation_source=annotation_source,
            labeler=labeler,
            relabel=relabel,
        )
        with tqdm(unit="sample", desc="Auto-labeling") as progress_bar:

            def report_progress(current: int, total: int) -> None:
                _show_progress(progress_bar=progress_bar, current=current, total=total)

            return auto_label_service.run_auto_label(
                request=request, report_progress=report_progress
            )


def _evaluation_of_dataset(collection_id: UUID) -> ImageDatasetEvaluate:
    """Get the evaluation of the dataset of a collection, without samples to evaluate."""
    return ImageDatasetEvaluate(
        session=db_manager.persistent_session(), collection_id=collection_id, sample_ids=()
    )


def _show_progress(progress_bar: tqdm[Any], current: int, total: int) -> None:
    progress_bar.total = total
    progress_bar.n = current
    progress_bar.refresh()
