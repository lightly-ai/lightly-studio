"""This module contains the API routes for sampling."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.collection import get_and_validate_collection_id
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import SamplingFilterError
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    grid_filter_sample_ids,
    similarity_utils,
)
from lightly_studio.resolvers.grid_filter import SamplingFilter
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.mcap_group_sequence_resolver.mcap_sequence_filter import (
    McapSequenceFilter,
)
from lightly_studio.resolvers.video_resolver.video_filter import VideoFilter
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import (
    SampleSelectionConfig,
    SamplingConfig,
    Strategy,
)
from lightly_studio.services import sampling_metadata, sampling_service
from lightly_studio.services.sampling_service import preselection_counts

sampling_router = APIRouter()


class SamplingScope(BaseModel):
    """Grid filters and text search that determine the sampling candidates."""

    similarity_search: bool = False
    filter: SamplingFilter | None = None


class SamplingPreviewRequest(SamplingScope):
    """Request model for sampling."""

    n_samples_to_select: int = Field(gt=0, description="Number of samples to select")
    strategies: list[Strategy]
    metadata_computations: list[sampling_metadata.MetadataComputation] = Field(default_factory=list)
    preselected_tag_id: UUID | None = Field(
        default=None,
        description=(
            "Sample tag whose samples should be considered already selected and included in the "
            "result"
        ),
    )


class SamplingRequest(SamplingPreviewRequest):
    """Sampling parameters and destination tag."""

    sampling_result_tag_name: str = Field(min_length=1, description="Name for the result tag")


class SamplingResponse(BaseModel):
    """Response model for sampling."""

    n_samples_without_embedding: int = Field(
        description="Number of samples left out because they have no embedding"
    )
    n_samples_selected: int = Field(
        description="Number of samples in the result tag, preselected samples included"
    )


@sampling_router.post(
    "/collections/{collection_id}/sampling",
    dependencies=[Depends(authorization.require(action=Action.SAMPLING_RUN))],
)
def create_sampling(
    session: SessionDep,
    collection: Annotated[
        CollectionTable,
        Depends(get_and_validate_collection_id),
    ],
    request: SamplingRequest,
) -> SamplingResponse:
    """Create a combination sampling on the collection.

    This endpoint performs combination sampling using embeddings and metadata.
    The selected samples are tagged with the specified tag name.

    Args:
        session: Database session dependency.
        collection: collection to perform sampling on.
        request: Sampling parameters including sample count and tag name.

    Returns:
        A response with the number of samples left out because they have no embedding, and
        the number of samples in the result tag.

    Raises:
        ValueError: If sampling parameters are invalid.
    """
    config, input_sample_ids = _prepare_sampling(
        session=session, collection=collection, request=request
    )
    sampling_metadata.compute_metadata(
        session=session, collection=collection, computations=request.metadata_computations
    )
    result = sampling_via_db.sampling_via_database(
        session=session,
        config=SamplingConfig(
            **config.model_dump(), sampling_result_tag_name=request.sampling_result_tag_name
        ),
        input_sample_ids=input_sample_ids,
        required_embedding_model_names=sampling_metadata.get_embedding_model_names(
            computations=request.metadata_computations
        ),
    )
    return SamplingResponse(
        n_samples_without_embedding=result.n_samples_without_embedding,
        n_samples_selected=result.n_samples_selected,
    )


@sampling_router.post(
    "/collections/{collection_id}/sampling/preview",
    dependencies=[Depends(authorization.require(action=Action.SAMPLING_RUN))],
)
def preview_sampling(
    session: SessionDep,
    collection: Annotated[CollectionTable, Depends(get_and_validate_collection_id)],
    request: SamplingPreviewRequest,
) -> list[UUID]:
    """Return the sampled IDs without saving a tag or computed metadata."""
    config, input_sample_ids = _prepare_sampling(
        session=session, collection=collection, request=request
    )
    return sampling_service.preview_sampling(
        session=session,
        collection=collection,
        config=config,
        input_sample_ids=input_sample_ids,
        computations=request.metadata_computations,
    )


@sampling_router.post(
    "/collections/{collection_id}/sampling/preselection/{tag_id}",
    dependencies=[Depends(authorization.require(action=Action.SAMPLING_RUN))],
)
def count_sampling_preselection(
    session: SessionDep,
    collection: Annotated[CollectionTable, Depends(get_and_validate_collection_id)],
    tag_id: UUID,
    scope: SamplingScope,
) -> preselection_counts.PreselectionCounts:
    """Count additional candidates and preselected samples outside the current filters."""
    return preselection_counts.count(
        session=session,
        collection_id=collection.collection_id,
        tag_id=tag_id,
        candidates=_candidate_query(session=session, collection=collection, scope=scope),
    )


def _prepare_sampling(
    session: Session, collection: CollectionTable, request: SamplingPreviewRequest
) -> tuple[SampleSelectionConfig, list[UUID]]:
    query = _candidate_query(session=session, collection=collection, scope=request)
    input_sample_ids = list(session.exec(query).all())
    preselected_tag_name = sampling_service.validate_preselection(
        session=session,
        collection_id=collection.collection_id,
        preselected_tag_id=request.preselected_tag_id,
        input_sample_ids=input_sample_ids,
        n_samples_to_select=request.n_samples_to_select,
    )
    return (
        SampleSelectionConfig(
            collection_id=collection.collection_id,
            n_samples_to_select=request.n_samples_to_select,
            strategies=request.strategies,
            preselected_tag_name=preselected_tag_name,
        ),
        input_sample_ids,
    )


def _candidate_query(
    session: Session, collection: CollectionTable, scope: SamplingScope
) -> SelectOfScalar[UUID]:
    filter_types: dict[SampleType, type[SamplingFilter]] = {
        SampleType.IMAGE: ImageFilter,
        SampleType.VIDEO: VideoFilter,
        SampleType.SEQUENCE: McapSequenceFilter,
    }
    filter_type = filter_types.get(collection.sample_type)
    if filter_type is None:
        raise SamplingFilterError(
            "Sampling is only supported for image, video and sequence collections."
        )
    if scope.filter is not None and not isinstance(scope.filter, filter_type):
        raise SamplingFilterError(
            f"Invalid filter type for {collection.sample_type.value} collection."
        )
    query = grid_filter_sample_ids.build_sample_ids_query(
        session=session,
        collection_id=collection.collection_id,
        grid_filter=scope.filter or filter_type(),
    )
    if not scope.similarity_search:
        return query
    model_id = collection_embedding_model_resolver.get_default_by_collection_id(
        session=session, collection_id=collection.collection_id
    )
    return similarity_utils.apply_similarity_join(
        query=query, sample_id_column=SampleTable.sample_id, embedding_model_id=model_id
    )
