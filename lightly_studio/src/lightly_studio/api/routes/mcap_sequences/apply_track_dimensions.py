"""Route that gives all cuboids of an object track the dimensions of one cuboid."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.mcap_sequence_tracks import TrackDimensionsView
from lightly_studio.services import recording_service

apply_track_dimensions_router = APIRouter()


class ApplyTrackDimensionsInput(BaseModel):
    """The cuboid whose dimensions are applied, and its annotation source."""

    source_annotation_id: UUID
    annotation_source_id: UUID


@apply_track_dimensions_router.post(
    "/tracks/{track_id}/apply-dimensions",
    response_model=TrackDimensionsView,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def apply_track_dimensions(
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    sequence_id: Annotated[UUID, Path(title="Sequence ID")],
    track_id: Annotated[UUID, Path(title="Object track ID")],
    body: ApplyTrackDimensionsInput,
) -> TrackDimensionsView:
    """Give every cuboid of the track the dimensions of the source cuboid.

    Raises:
        NotFoundError: If the sequence does not belong to the dataset.
    """
    view = recording_service.apply_track_dimensions(
        session=session,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        track_id=track_id,
        source_annotation_id=body.source_annotation_id,
        annotation_source_id=body.annotation_source_id,
    )
    if view is None:
        raise NotFoundError(f"MCAP sequence {sequence_id} not found in dataset {dataset_id}.")
    return view
