"""This module contains the API routes for sampling."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, ValidationInfo, field_validator
from sqlmodel import Session

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.api.collection import get_and_validate_collection_id
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.collection import CollectionTable
from lightly_studio.resolvers import sampling_candidates, tag_resolver
from lightly_studio.resolvers.sampling_candidates import SamplingScope
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import (
    SampleSelectionConfig,
    SamplingConfig,
    Strategy,
)
from lightly_studio.services import sampling_metadata, sampling_service
from lightly_studio.services.sampling_service import preselection_counts
from lightly_studio.services.sampling_service.preselection_counts import PreselectionCounts

sampling_router = APIRouter()


class SamplingPreviewRequest(SamplingScope):
    """Request model for sampling."""

    n_samples_to_select: int = Field(ge=0, description="Number of additional samples to select")
    strategies: list[Strategy]
    metadata_computations: list[sampling_metadata.MetadataComputation] = Field(default_factory=list)
    preselected_tag_id: UUID | None = Field(
        default=None,
        description=(
            "Sample tag whose samples should be considered already selected and included in the "
            "result"
        ),
    )

    expected_preselected_count: int | None = Field(
        default=None,
        validate_default=True,
        ge=0,
        description="Expected retained tag size for a capped selection. Save to a new tag.",
    )

    @field_validator("expected_preselected_count")
    @classmethod
    def validate_retained_count(cls, count: int | None, info: ValidationInfo) -> int | None:
        """Allow zero additions only for a nonempty, size-checked retained selection."""
        if "preselected_tag_id" not in info.data:
            # Pydantic already reported a malformed tag ID.
            return count
        if count is not None and info.data["preselected_tag_id"] is None:
            raise ValueError("An expected retained count requires a preselected tag.")
        if info.data.get("n_samples_to_select") == 0 and not count:
            raise ValueError("Select at least one sample or retain a nonempty tag.")
        return count


class SamplingRequest(SamplingPreviewRequest):
    """Sampling parameters and destination tag."""

    sampling_result_tag_name: str = Field(min_length=1, description="Name for the result tag")
    require_new_tag: bool = Field(
        default=False, description="Require a new result tag when extending a preselection"
    )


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
    write_guard: SampleWriteGuardDep,
) -> SamplingResponse:
    """Create a combination sampling on the collection.

    This endpoint performs combination sampling using embeddings and metadata.
    The selected samples are tagged with the specified tag name.

    Args:
        session: Database session dependency.
        collection: collection to perform sampling on.
        request: Sampling parameters including sample count and tag name.
        write_guard: Checks a write to each sample that the sampling can tag.

    Returns:
        A response with the number of samples left out because they have no embedding, and
        the number of samples in the result tag.

    Raises:
        ValueError: If sampling parameters are invalid.
    """
    config, inputs = _prepare_sampling(session=session, collection=collection, request=request)
    needs_new_tag = request.require_new_tag or request.expected_preselected_count is not None
    if needs_new_tag and request.sampling_result_tag_name == config.preselected_tag_name:
        raise ValueError("The result tag already exists. Choose a new name.")
    is_selecting = request.n_samples_to_select > 0
    # The candidates include the preselected samples.
    write_guard.check_samples(
        action=Action.TAG_WRITE,
        sample_ids=inputs.input_sample_ids if is_selecting else inputs.preselected_sample_ids,
    )
    if not is_selecting:
        n_samples_selected = tag_resolver.create_result_tag(
            session=session,
            collection_id=collection.collection_id,
            tag_name=request.sampling_result_tag_name,
            selected_sample_ids=inputs.preselected_sample_ids,
            existing_tag_id=None,
        )
        return SamplingResponse(
            n_samples_selected=n_samples_selected, n_samples_without_embedding=0
        )
    sampling_metadata.compute_metadata(
        session=session, collection=collection, computations=request.metadata_computations
    )
    result = sampling_via_db.sample_and_tag(
        session=session,
        inputs=inputs,
        config=SamplingConfig(
            **config.model_dump(), sampling_result_tag_name=request.sampling_result_tag_name
        ),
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
    config, inputs = _prepare_sampling(session=session, collection=collection, request=request)
    if request.n_samples_to_select == 0:
        return list(inputs.preselected_sample_ids)
    return sampling_service.preview_sampling(
        session=session,
        collection=collection,
        config=config,
        inputs=inputs,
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
) -> PreselectionCounts:
    """Count additional candidates and preselected samples outside the current filters."""
    return preselection_counts.count(
        session=session,
        collection_id=collection.collection_id,
        tag_id=tag_id,
        candidates=sampling_candidates.build_query(
            session=session, collection=collection, scope=scope
        ),
    )


def _prepare_sampling(
    session: Session, collection: CollectionTable, request: SamplingPreviewRequest
) -> tuple[SampleSelectionConfig, sampling_via_db.SamplingInputs]:
    input_sample_ids = sampling_candidates.get_sample_ids(
        session=session, collection=collection, scope=request
    )
    preselected_tag_name, inputs = sampling_service.resolve_sampling_inputs(
        session=session,
        collection_id=collection.collection_id,
        preselected_tag_id=request.preselected_tag_id,
        input_sample_ids=input_sample_ids,
    )
    sampling_service.validate_preselection(
        inputs=inputs,
        n_samples_to_select=request.n_samples_to_select,
        expected_preselected_count=request.expected_preselected_count,
    )
    return (
        SampleSelectionConfig(
            collection_id=collection.collection_id,
            n_samples_to_select=request.n_samples_to_select,
            strategies=request.strategies,
            preselected_tag_name=preselected_tag_name,
        ),
        inputs,
    )
