"""Route that writes a snapshot of an object track's cuboids back."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.services import recording_service

restore_track_cuboids_router = APIRouter()


class RestoreTrackCuboidsInput(BaseModel):
    """The annotation source and the cuboids to write back."""

    annotation_source_id: UUID
    cuboids: list[TrackCuboidSnapshot]


class RestoreTrackCuboidsView(BaseModel):
    """The number of restored cuboids."""

    restored_count: int


@restore_track_cuboids_router.post(
    "/tracks/{track_id}/restore-cuboids",
    response_model=RestoreTrackCuboidsView,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def restore_track_cuboids(
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    sequence_id: Annotated[UUID, Path(title="Sequence ID")],
    track_id: Annotated[UUID, Path(title="Object track ID")],
    body: RestoreTrackCuboidsInput,
) -> RestoreTrackCuboidsView:
    """Set the track's cuboids to the geometry of a snapshot.

    Raises:
        NotFoundError: If the sequence does not belong to the dataset.
    """
    restored = recording_service.restore_track_cuboids(
        session=session,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        track_id=track_id,
        annotation_source_id=body.annotation_source_id,
        cuboids=body.cuboids,
    )
    if restored is None:
        raise NotFoundError(f"MCAP sequence {sequence_id} not found in dataset {dataset_id}.")
    return RestoreTrackCuboidsView(restored_count=restored)
