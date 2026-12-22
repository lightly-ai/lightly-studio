"""API routes for collection captions."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Path
from pydantic import BaseModel

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.caption import CaptionCreate, CaptionTable, CaptionView
from lightly_studio.resolvers import caption_resolver, sample_resolver


# TODO(jonas, 11/2025): Use CaptionCreate instead when CaptionTable is linked to SampleTable.
class CaptionCreateInput(BaseModel):
    """API interface to create caption."""

    parent_sample_id: UUID
    text: str = ""

    # Optional temporal bounds for the caption's sample.
    start_time_s: float | None = None
    end_time_s: float | None = None


class CaptionUpdateInput(BaseModel):
    """API interface to update a caption's text and/or temporal span."""

    text: str | None = None
    start_time_s: float | None = None
    end_time_s: float | None = None


captions_router = APIRouter(prefix="/collections/{collection_id}", tags=["captions"])


@captions_router.put(
    "/captions/{sample_id}",
    response_model=CaptionView,
    dependencies=[Depends(authorization.require(action=Action.CAPTION_WRITE))],
)
def update_caption(
    session: SessionDep,
    sample_id: Annotated[
        UUID,
        Path(title="Caption ID", description="ID of the caption to update"),
    ],
    caption_update: Annotated[CaptionUpdateInput, Body()],
    write_guard: SampleWriteGuardDep,
) -> CaptionTable:
    """Update an existing caption's text and/or temporal span."""
    write_guard.check_captions(caption_ids=[sample_id])
    return caption_resolver.update(
        session=session,
        sample_id=sample_id,
        text=caption_update.text,
        start_time_s=caption_update.start_time_s,
        end_time_s=caption_update.end_time_s,
    )


@captions_router.get("/captions/{sample_id}", response_model=CaptionView)
def get_caption(
    session: SessionDep,
    sample_id: Annotated[UUID, Path(title="Caption ID")],
) -> CaptionTable:
    """Retrieve an existing annotation from the database."""
    captions = caption_resolver.get_by_ids(session, [sample_id])
    if not captions:
        raise ValueError(f"Caption with ID {sample_id} not found.")

    return captions[0]


@captions_router.post(
    "/captions",
    response_model=CaptionView,
    dependencies=[Depends(authorization.require(action=Action.CAPTION_WRITE))],
)
def create_caption(
    session: SessionDep,
    create_caption_input: Annotated[CaptionCreateInput, Body()],
    write_guard: SampleWriteGuardDep,
) -> CaptionTable:
    """Create a new caption."""
    write_guard.check_samples(
        action=Action.CAPTION_WRITE, sample_ids=[create_caption_input.parent_sample_id]
    )
    # Get the parent sample
    parent_sample = sample_resolver.get_by_id(
        session=session, sample_id=create_caption_input.parent_sample_id
    )
    if parent_sample is None:
        raise ValueError(f"Sample with ID {create_caption_input.parent_sample_id} not found.")

    # Create the caption
    sample_ids = caption_resolver.create_many(
        session=session,
        parent_collection_id=parent_sample.collection_id,
        captions=[
            CaptionCreate(
                parent_sample_id=create_caption_input.parent_sample_id,
                text=create_caption_input.text,
                start_time_s=create_caption_input.start_time_s,
                end_time_s=create_caption_input.end_time_s,
            ),
        ],
    )
    if len(sample_ids) != 1:
        raise RuntimeError("Expected exactly one caption to be created.")

    # Fetch and return the created caption
    return caption_resolver.get_by_ids(session=session, sample_ids=sample_ids)[0]


@captions_router.delete(
    "/captions/{sample_id}",
    dependencies=[Depends(authorization.require(action=Action.CAPTION_WRITE))],
)
def delete_caption(
    session: SessionDep,
    sample_id: Annotated[UUID, Path(title="Caption ID", description="ID of the caption to delete")],
    write_guard: SampleWriteGuardDep,
) -> dict[str, str]:
    """Delete a caption from the database."""
    write_guard.check_captions(caption_ids=[sample_id])
    try:
        caption_resolver.delete_caption(session=session, sample_id=sample_id)
    except ValueError as e:
        raise HTTPException(
            status_code=HTTP_STATUS_NOT_FOUND,
            detail="Caption not found",
        ) from e
    return {"status": "deleted"}
