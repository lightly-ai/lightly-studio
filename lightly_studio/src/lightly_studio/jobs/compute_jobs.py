"""Background jobs that compute metadata.

The input of each job is the body of its v1 route with the key `collection_id` added.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import JsonValue

from lightly_studio.database import db_manager
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.compute_job import ComputeTypicalityBody
from lightly_studio.services import compute_metadata_service

COMPUTE_TYPICALITY = "compute_typicality"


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


def _collection_id(job_input: JobInput) -> UUID:
    return UUID(str(job_input["collection_id"]))
