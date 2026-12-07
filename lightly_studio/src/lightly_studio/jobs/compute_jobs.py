"""Background jobs that compute metadata and sample.

The input of each job is the body of its v1 route with the key `collection_id` added.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import JsonValue

from lightly_studio.database import db_manager
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.compute_job import (
    ComputeSimilarityBody,
    ComputeTypicalityBody,
    SamplingBody,
)
from lightly_studio.services import compute_metadata_service, sampling_service

COMPUTE_TYPICALITY = "compute_typicality"
COMPUTE_SIMILARITY = "compute_similarity"
SAMPLING = "sampling"


def compute_typicality(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Compute the typicality of each sample and store it as metadata. Return None.

    Raises:
        ValueError: If the embedding model does not exist.
    """
    body = ComputeTypicalityBody.model_validate(job_input)
    with db_manager.session() as session:
        compute_metadata_service.compute_typicality_metadata(
            session=session,
            collection_id=_collection_id(job_input=job_input),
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
    body = ComputeSimilarityBody.model_validate(job_input)
    collection_id = _collection_id(job_input=job_input)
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
    body = SamplingBody.model_validate(job_input)
    body.check_collection(collection_id=_collection_id(job_input=job_input))
    with db_manager.session() as session:
        sampling_service.sample_matching_images(
            session=session, config=body.config, request=body.request, limit=body.limit
        )
    return None


def _collection_id(job_input: JobInput) -> UUID:
    return UUID(str(job_input["collection_id"]))
