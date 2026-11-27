"""Route that returns the track quality values and warnings of an MCAP sequence."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Query

from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.track_quality import TrackQualityListView
from lightly_studio.services import recording_service

get_track_quality_router = APIRouter()


@get_track_quality_router.get("/track-quality", response_model=TrackQualityListView)
def get_track_quality(
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    sequence_id: Annotated[UUID, Path(title="Sequence ID")],
    annotation_source_id: Annotated[
        UUID | None,
        Query(description="Only return track annotations from this annotation source."),
    ] = None,
) -> TrackQualityListView:
    """Return the per-tick values and warnings of the tracks of one sequence."""
    result = recording_service.get_track_quality(
        session=session,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        annotation_source_id=annotation_source_id,
    )
    if result is None:
        raise NotFoundError(f"MCAP sequence {sequence_id} not found in dataset {dataset_id}.")
    return result
