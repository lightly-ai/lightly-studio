"""Route that returns the motion of the ego frame in an MCAP sequence."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path

from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.ego_motion import EgoMotionView
from lightly_studio.services import recording_service

get_ego_motion_router = APIRouter()


@get_ego_motion_router.get("/ego-motion", response_model=EgoMotionView)
def get_ego_motion(
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    sequence_id: Annotated[UUID, Path(title="Sequence ID")],
) -> EgoMotionView:
    """Return the per-tick motion values of the ego frame of one sequence."""
    result = recording_service.get_ego_motion(
        session=session, dataset_id=dataset_id, sequence_id=sequence_id
    )
    if result is None:
        raise NotFoundError(f"MCAP sequence {sequence_id} not found in dataset {dataset_id}.")
    return result
