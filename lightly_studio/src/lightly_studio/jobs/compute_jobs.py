"""Background jobs that compute metadata, sample and evaluate.

The input of each job is the body of its v1 route with the key `collection_id` added. The input of
the sampling job can also have the checked sample IDs.
"""

from __future__ import annotations

from pydantic import JsonValue

from lightly_studio.database import db_manager
from lightly_studio.jobs import job_function
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.compute_job import (
    ComputeSimilarityBody,
    ComputeTypicalityBody,
    EvaluateBody,
    SamplingJobBody,
)
from lightly_studio.sampling import sampling_via_db
from lightly_studio.services import compute_metadata_service, evaluation_service, sampling_service

COMPUTE_TYPICALITY = "compute_typicality"
COMPUTE_SIMILARITY = "compute_similarity"
SAMPLING = "sampling"
EVALUATE = "evaluate"


def compute_typicality(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Compute the typicality of each sample and store it as metadata. Return None.

    Raises:
        ValueError: If the embedding model does not exist.
    """
    body = job_function.parse_body(body_class=ComputeTypicalityBody, job_input=job_input)
    with db_manager.session() as session:
        compute_metadata_service.compute_typicality_metadata(
            session=session,
            collection_id=job_function.get_collection_id(job_input=job_input),
            embedding_model_name=body.embedding_model_name,
            metadata_name=body.metadata_name,
        )
    return None


def compute_similarity(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Compute the similarity of each sample to the tagged samples and store it as metadata.

    Returns:
        The metadata key for the values.

    Raises:
        ValueError: If the query tag or the embedding model does not exist.
    """
    body = job_function.parse_body(body_class=ComputeSimilarityBody, job_input=job_input)
    collection_id = job_function.get_collection_id(job_input=job_input)
    with db_manager.session() as session:
        return compute_metadata_service.compute_similarity_metadata(
            session=session,
            collection_id=collection_id,
            query_tag_id=compute_metadata_service.get_query_tag_id(
                session=session, collection_id=collection_id, query_tag_name=body.query_tag_name
            ),
            embedding_model_name=body.embedding_model_name,
            metadata_name=body.metadata_name,
        )


def sampling(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Sample from the matching image samples and tag the result. Return None.

    Raises:
        CollectionMismatchError: If the config is for another collection than the job.
        ValueError: If the collection is not an image collection.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    body = job_function.parse_body(body_class=SamplingJobBody, job_input=job_input)
    body.check_collection(collection_id=job_function.get_collection_id(job_input=job_input))
    with db_manager.session() as session:
        if body.checked_sample_ids is not None:
            sampling_via_db.sampling_via_database(
                session=session, config=body.config, input_sample_ids=body.checked_sample_ids
            )
            return None
        sampling_service.sample_matching_images(
            session=session, config=body.config, request=body.request, limit=body.limit
        )
    return None


def evaluate(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Create an evaluation run on the matching image samples and store its metrics.

    Returns:
        The JSON form of the `EvaluationResult` of the run.

    Raises:
        ValueError: If the collection is not an image collection, or an annotation source
            is not valid for the task.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    body = job_function.parse_body(body_class=EvaluateBody, job_input=job_input)
    with db_manager.session() as session:
        result = evaluation_service.evaluate_matching_images(
            session=session,
            collection_id=job_function.get_collection_id(job_input=job_input),
            request=body.request,
            limit=body.limit,
            task=body.task,
        )
    return result.model_dump(mode="json")
