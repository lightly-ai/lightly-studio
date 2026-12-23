"""Sampling from the image samples that match a sample query."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import SamplingConfig
from lightly_studio.services.sample_services import sample_query_service


def sample_matching_images(
    session: Session, config: SamplingConfig, request: SampleQueryRequest, limit: int | None
) -> None:
    """Sample from the matching image samples and tag the result with the tag of `config`.

    Args:
        session: The database session.
        config: The sampling config. It also sets the collection.
        request: The filter, the sort and the offset of the samples to sample from. The
            `cursor` and the `limit` of the request are not used.
        limit: The maximum number of samples to sample from. None uses all.

    Raises:
        ValueError: If the collection is not an image collection.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    sample_query_service.check_image_collection(session=session, collection_id=config.collection_id)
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
