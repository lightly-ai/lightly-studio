"""Compute transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx
from pydantic import BaseModel, JsonValue, TypeAdapter

from lightly_studio.errors import EvaluationNotFoundError
from lightly_studio.models.compute_job import (
    ComputeSimilarityBody,
    ComputeTypicalityBody,
    EvaluateBody,
    SamplingBody,
)
from lightly_studio.models.evaluation_confusion_matrix import ConfusionMatrix
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.models.evaluation_run import EvaluationRunView
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView
from lightly_studio.models.evaluation_task import EvaluationResult, EvaluationTask
from lightly_studio.models.job import JobStartedView
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.models.validation_report import ValidateAnnotationsBody, ValidationReport
from lightly_studio.sampling.sampling_config import SamplingConfig
from lightly_studio.transport.remote import http_requests
from lightly_studio.transport.remote.http_job import Job

# The validation of a large dataset can take longer than the read timeout of the client.
_VALIDATE_TIMEOUT = httpx.Timeout(timeout=5.0, read=None)


class HttpComputeTransport:
    """Implements `ComputeTransport` over HTTP.

    Each computation that writes runs on the server as a background job, so that a large dataset
    does not hit the request timeout. A method starts the job and waits until it ends. The
    annotation validation is one request without a read timeout.
    """

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def compute_typicality(
        self, collection_id: UUID, embedding_model_name: str | None, metadata_name: str
    ) -> None:
        """Compute the typicality of each sample and store it as metadata.

        Raises:
            ValueError: If the embedding model does not exist.
            JobFailedError: If the job fails.
        """
        self._run_job(
            path=f"/collections/{collection_id}/metadata:computeTypicality",
            body=ComputeTypicalityBody(
                embedding_model_name=embedding_model_name, metadata_name=metadata_name
            ),
        )

    def compute_similarity(
        self,
        collection_id: UUID,
        query_tag_name: str,
        embedding_model_name: str | None,
        metadata_name: str | None,
    ) -> str:
        """Compute the similarity of each sample to the tagged samples and store it as metadata.

        Raises:
            ValueError: If the query tag or the embedding model does not exist.
            JobFailedError: If the job fails.
        """
        metadata_key = self._run_job(
            path=f"/collections/{collection_id}/metadata:computeSimilarity",
            body=ComputeSimilarityBody(
                query_tag_name=query_tag_name,
                embedding_model_name=embedding_model_name,
                metadata_name=metadata_name,
            ),
        )
        return TypeAdapter(str).validate_python(metadata_key)

    def sampling(
        self, config: SamplingConfig, request: SampleQueryRequest, limit: int | None
    ) -> None:
        """Sample from the matching image samples and tag the result with the tag of `config`.

        Raises:
            ValueError: If the collection is not an image collection, or the config or the query
                is not valid.
            JobFailedError: If the job fails for a different reason.
        """
        self._run_job(
            path=f"/collections/{config.collection_id}/samples:runSampling",
            body=SamplingBody(config=config, request=request, limit=limit),
        )

    def sampling_by_ids(self, config: SamplingConfig, sample_ids: Sequence[UUID]) -> None:
        """Sample from samples by ID. Only the local transport supports it."""
        raise NotImplementedError("Sampling by sample IDs is not supported over HTTP.")

    def evaluate(
        self,
        collection_id: UUID,
        request: SampleQueryRequest,
        limit: int | None,
        task: EvaluationTask,
    ) -> EvaluationResult:
        """Create an evaluation run on the matching image samples and store its metrics.

        Raises:
            ValueError: If the collection is not an image collection, or the task or the query
                is not valid.
            JobFailedError: If the job fails for a different reason.
        """
        result = self._run_job(
            path=f"/collections/{collection_id}/evaluation_runs",
            body=EvaluateBody(request=request, limit=limit, task=task),
        )
        return EvaluationResult.model_validate(result)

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
                or the query is not valid.
            NotImplementedError: If the server is older and has no route for it.
            httpx.HTTPStatusError: If the server fails, or the collection does not exist.
        """
        report = http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}/annotations:validate",
            body=ValidateAnnotationsBody(
                request=request, limit=limit, annotation_source=annotation_source
            ).model_dump(mode="json"),
            timeout=_VALIDATE_TIMEOUT,
        )
        return ValidationReport.model_validate(report)

    def list_evaluation_runs(self, collection_id: UUID) -> list[EvaluationRunView]:
        """List the evaluation runs of the dataset of a collection, newest first.

        Raises:
            EvaluationNotFoundError: If the collection does not exist. It is a ValueError.
        """
        runs = http_requests.get(
            client=self._client, path=f"/collections/{collection_id}/evaluation_runs"
        )
        if runs is None:
            raise EvaluationNotFoundError(f"Collection {collection_id} not found.")
        return [EvaluationRunView.model_validate(run) for run in runs]

    def get_evaluation_confusion_matrix(self, collection_id: UUID, run_id: UUID) -> ConfusionMatrix:
        """Get the confusion matrix of an evaluation run of the dataset of a collection.

        Raises:
            EvaluationNotFoundError: If the collection or the run does not exist. It is a
                ValueError.
            NotImplementedError: If the task type of the run has no confusion matrix.
        """
        matrix = self._get_run_resource(
            collection_id=collection_id, run_id=run_id, resource="confusion_matrix"
        )
        return ConfusionMatrix.model_validate(matrix)

    def get_evaluation_metrics(self, collection_id: UUID, run_id: UUID) -> EvaluationMetrics:
        """Get the aggregate metrics of an evaluation run of the dataset of a collection.

        Raises:
            EvaluationNotFoundError: If the collection or the run does not exist. It is a
                ValueError.
            NotImplementedError: If the task type of the run has no confusion matrix.
        """
        metrics = self._get_run_resource(
            collection_id=collection_id, run_id=run_id, resource="metrics"
        )
        return EvaluationMetrics.model_validate(metrics)

    def get_evaluation_sample_metrics(
        self, collection_id: UUID, run_id: UUID
    ) -> list[EvaluationSampleMetricView]:
        """Get the per-sample metrics of an evaluation run of the dataset of a collection.

        Raises:
            EvaluationNotFoundError: If the collection or the run does not exist. It is a
                ValueError.
        """
        sample_metrics = self._get_run_resource(
            collection_id=collection_id, run_id=run_id, resource="sample_metrics"
        )
        return [EvaluationSampleMetricView.model_validate(metric) for metric in sample_metrics]

    def _run_job(self, path: str, body: BaseModel) -> JsonValue:
        """Start a job with a POST request to a v1 path, wait until it ends and return its result.

        Raises:
            JobFailedError: If the job fails.
            ValueError: If the server rejects the request with status 400 or 422.
        """
        started = http_requests.post(
            client=self._client, path=path, body=body.model_dump(mode="json")
        )
        job_id = JobStartedView.model_validate(started).job_id
        return Job(client=self._client, job_id=job_id).wait()

    def _get_run_resource(self, collection_id: UUID, run_id: UUID, resource: str) -> Any:
        """Get a resource of an evaluation run.

        Raises:
            EvaluationNotFoundError: If the collection or the run does not exist.
        """
        body = http_requests.get(
            client=self._client,
            path=f"/collections/{collection_id}/evaluation_runs/{run_id}/{resource}",
        )
        if body is None:
            raise EvaluationNotFoundError(
                f"Collection {collection_id} or evaluation run {run_id} not found."
            )
        return body
