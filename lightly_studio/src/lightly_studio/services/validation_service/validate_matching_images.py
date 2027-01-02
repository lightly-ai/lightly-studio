"""Annotation validation of the image samples that match a sample query."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.models.validation_report import ValidationReport
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services.sample_services import sample_query_service
from lightly_studio.validation import run_validation


def validate_matching_images(
    session: Session,
    collection_id: UUID,
    request: SampleQueryRequest,
    limit: int | None,
    annotation_source: str,
) -> ValidationReport:
    """Check the object-detection annotations of the matching image samples.

    Args:
        session: The database session.
        collection_id: The ID of the collection.
        request: The filter, the sort and the offset of the samples to check. The `cursor` and
            the `limit` of the request are not used.
        limit: The maximum number of samples to check. None checks all.
        annotation_source: The name of the annotation source to check.

    Returns:
        A report of the flagged annotations.

    Raises:
        ValueError: If the collection is not an image collection, or the annotation source does
            not exist or has annotations other than object-detection boxes.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    sample_query_service.check_image_collection(session=session, collection_id=collection_id)
    root = collection_resolver.get_root_collection(session=session, collection_id=collection_id)
    return run_validation.validate_object_detection(
        session=session,
        collection_id=root.collection_id,
        annotation_source=annotation_source,
        sample_ids=sample_query_service.get_sample_ids(
            session=session,
            collection_id=collection_id,
            sample_type=SampleType.IMAGE,
            request=request,
            limit=limit,
        ),
    )
