"""This module contains the API routes for managing samples."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NOT_FOUND,
)
from lightly_studio.api.routes.api.validators import Paginated, PaginatedWithCursor
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.adjacents import AdjacentResultView
from lightly_studio.models.sample import SampleViewsWithCount
from lightly_studio.resolvers import (
    sample_resolver,
    tag_resolver,
)
from lightly_studio.resolvers.sample_resolver.get_filtered_samples import SamplesWithCount
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from lightly_studio.services import sample_services
from lightly_studio.services.sample_services.sample_adjacents_service import (
    AdjacentRequest,
)

sample_router = APIRouter(tags=["sample"])


class ReadSamplesRequest(BaseModel):
    """Request body for reading samples."""

    filters: SampleFilter = Field(description="Filter parameters for samples")


@sample_router.post(
    "/collections/{collection_id}/samples/list",
    response_model=SampleViewsWithCount,
)
def read_samples(
    session: SessionDep,
    collection_id: Annotated[
        UUID, Path(title="Collection Id", description="The ID of the collection")
    ],
    body: ReadSamplesRequest,
    pagination: Annotated[PaginatedWithCursor, Depends()],
) -> SamplesWithCount:
    """Retrieve a list of samples from the database with optional filtering.

    Args:
        session: The database session.
        collection_id: The ID of the collection to retrieve samples from.
        body: Optional request body containing filters.
        pagination: Pagination parameters (cursor and limit).

    Returns:
        A list of filtered samples.
    """
    return sample_resolver.get_filtered_samples(
        session=session,
        collection_id=collection_id,
        filters=body.filters,
        pagination=Paginated(offset=pagination.offset, limit=pagination.limit),
    )


@sample_router.post(
    "/collections/{collection_id}/samples/{sample_id}/tag/{tag_id}",
    status_code=HTTP_STATUS_CREATED,
    dependencies=[Depends(authorization.require(action=Action.TAG_WRITE))],
)
def add_tag_to_sample(
    session: SessionDep,
    sample_id: UUID,
    # TODO(Michal, 10/2025): Remove unused collection_id.
    collection_id: Annotated[  # noqa: ARG001
        UUID, Path(title="Collection Id", description="The ID of the collection")
    ],
    tag_id: UUID,
    write_guard: SampleWriteGuardDep,
) -> bool:
    """Add sample to a tag."""
    write_guard.check_samples(action=Action.TAG_WRITE, sample_ids=[sample_id])
    sample = sample_resolver.get_by_id(session=session, sample_id=sample_id)
    if not sample:
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail=f"Sample {sample_id} not found",
        )

    if not tag_resolver.add_tag_to_sample(session=session, tag_id=tag_id, sample=sample):
        raise HTTPException(status_code=HTTP_STATUS_NOT_FOUND, detail=f"Tag {tag_id} not found")

    return True


@sample_router.delete(
    "/collections/{collection_id}/samples/{sample_id}/tag/{tag_id}",
    dependencies=[Depends(authorization.require(action=Action.TAG_WRITE))],
)
def remove_tag_from_sample(
    session: SessionDep,
    tag_id: UUID,
    # TODO(Michal, 10/2025): Remove unused collection_id.
    collection_id: Annotated[  # noqa: ARG001
        UUID, Path(title="Collection Id", description="The ID of the collection")
    ],
    sample_id: UUID,
    write_guard: SampleWriteGuardDep,
) -> bool:
    """Remove sample from a tag."""
    write_guard.check_samples(action=Action.TAG_WRITE, sample_ids=[sample_id])
    sample = sample_resolver.get_by_id(session=session, sample_id=sample_id)
    if not sample:
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail=f"Sample {sample_id} not found",
        )

    if not tag_resolver.remove_tag_from_sample(session=session, tag_id=tag_id, sample=sample):
        raise HTTPException(status_code=HTTP_STATUS_NOT_FOUND, detail=f"Tag {tag_id} not found")

    return True


@sample_router.post("/samples/{sample_id}/adjacents")
def get_adjacent_samples(
    session: SessionDep,
    sample_id: Annotated[UUID, Path(title="Sample Id", description="The ID of the sample")],
    body: AdjacentRequest,
) -> AdjacentResultView | None:
    """Get adjacent samples for a given sample.

    Args:
        session: The database session.
        sample_id: The ID of the sample to get adjacents for.
        body: Request body with sample type, filters, and optional text embedding.

    Returns:
        The adjacent samples with previous/next IDs and position.
    """
    return sample_services.get_adjacent_samples(
        session=session,
        sample_id=sample_id,
        request=body,
    )
