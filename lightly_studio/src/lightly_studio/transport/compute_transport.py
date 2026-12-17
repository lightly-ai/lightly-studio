"""Transport protocol for computations on samples."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from lightly_studio.models.evaluation_confusion_matrix import ConfusionMatrix
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.models.evaluation_run import EvaluationRunView
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView
from lightly_studio.models.evaluation_task import EvaluationResult, EvaluationTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.models.validation_report import ValidationReport
from lightly_studio.sampling.sampling_config import SamplingConfig


class ComputeTransport(Protocol):
    """Runs metadata computations, sampling, evaluation and annotation validation.

    The server finds the matching samples, so a remote call sends no list of sample IDs.
    """

    def compute_typicality(
        self, collection_id: UUID, embedding_model_name: str | None, metadata_name: str
    ) -> None:
        """Compute the typicality of each sample and store it as metadata.

        Args:
            collection_id: The ID of the collection.
            embedding_model_name: The embedding model. None uses the default model.
            metadata_name: The metadata key for the values.

        Raises:
            ValueError: If the embedding model does not exist.
            JobFailedError: If the background job of a remote transport fails.
        """

    def compute_similarity(
        self,
        collection_id: UUID,
        query_tag_name: str,
        embedding_model_name: str | None,
        metadata_name: str | None,
    ) -> str:
        """Compute the similarity of each sample to the tagged samples and store it as metadata.

        Args:
            collection_id: The ID of the collection.
            query_tag_name: The tag of the query samples.
            embedding_model_name: The embedding model. None uses the default model.
            metadata_name: The metadata key for the values. None makes a new key.

        Returns:
            The metadata key for the values.

        Raises:
            ValueError: If the query tag or the embedding model does not exist.
            JobFailedError: If the background job of a remote transport fails.
        """

    def sampling(
        self, config: SamplingConfig, request: SampleQueryRequest, limit: int | None
    ) -> None:
        """Sample from the matching samples and tag the result with the tag of `config`.

        Only image collections are supported.

        Args:
            config: The sampling config. It also sets the collection.
            request: The filter, the sort and the offset of the samples to sample from. The
                `cursor` and the `limit` of the request are not used.
            limit: The maximum number of samples to sample from. None uses all.

        Raises:
            ValueError: If the collection is not an image collection.
            JobFailedError: If the background job of a remote transport fails.
        """

    def sampling_by_ids(self, config: SamplingConfig, sample_ids: Sequence[UUID]) -> None:
        """Sample from samples by ID and tag the result with the tag of `config`.

        Only the local transport supports it. It is for the samples of a query that `sampling`
        cannot send, for example a query of video frames.

        Args:
            config: The sampling config. It also sets the collection.
            sample_ids: The samples to sample from.
        """

    def evaluate(
        self,
        collection_id: UUID,
        request: SampleQueryRequest,
        limit: int | None,
        task: EvaluationTask,
    ) -> EvaluationResult:
        """Create an evaluation run on the matching samples and store its metrics.

        Args:
            collection_id: The ID of the collection.
            request: The filter, the sort and the offset of the samples to evaluate. The
                `cursor` and the `limit` of the request are not used.
            limit: The maximum number of samples to evaluate. None uses all.
            task: The evaluation run to create.

        Returns:
            The number of samples and annotations that the run uses.

        Raises:
            ValueError: If the collection does not exist or is not an image collection, or an
                annotation source is not valid for the task.
            JobFailedError: If the background job of a remote transport fails.
        """

    def validate_annotations(
        self,
        collection_id: UUID,
        request: SampleQueryRequest,
        limit: int | None,
        annotation_source: str,
    ) -> ValidationReport:
        """Check the object-detection annotations of the matching image samples.

        Args:
            collection_id: The ID of the collection.
            request: The filter, the sort and the offset of the samples to check. The `cursor`
                and the `limit` of the request are not used.
            limit: The maximum number of samples to check. None checks all.
            annotation_source: The name of the annotation source to check.

        Returns:
            A report of the flagged annotations.

        Raises:
            ValueError: If the collection is not an image collection, or the annotation source
                does not exist or has annotations other than object-detection boxes.
            QueryExprError: In local mode, if the filter or the sort uses an unknown field.
        """

    def list_evaluation_runs(self, collection_id: UUID) -> list[EvaluationRunView]:
        """List the evaluation runs of the dataset of a collection, newest first.

        Raises:
            ValueError: If the collection does not exist.
        """

    def get_evaluation_confusion_matrix(self, collection_id: UUID, run_id: UUID) -> ConfusionMatrix:
        """Get the confusion matrix of an evaluation run of the dataset of a collection.

        Raises:
            ValueError: If the collection does not exist, or the run does not exist in its dataset.
            NotImplementedError: If the task type of the run has no confusion matrix.
        """

    def get_evaluation_metrics(self, collection_id: UUID, run_id: UUID) -> EvaluationMetrics:
        """Get the aggregate metrics of an evaluation run of the dataset of a collection.

        Raises:
            ValueError: If the collection does not exist, or the run does not exist in its dataset.
            NotImplementedError: If the task type of the run has no confusion matrix.
        """

    def get_evaluation_sample_metrics(
        self, collection_id: UUID, run_id: UUID
    ) -> list[EvaluationSampleMetricView]:
        """Get the per-sample metrics of an evaluation run of the dataset of a collection.

        Raises:
            ValueError: If the collection does not exist, or the run does not exist in its dataset.
        """
