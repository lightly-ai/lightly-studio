"""Route that gives all cuboids of an object track the dimensions of one cuboid."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import AnnotationListenerDep
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.mcap_sequences.sequence_track_path import SequenceTrackPathDep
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
    path: SequenceTrackPathDep,
    body: ApplyTrackDimensionsInput,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> TrackDimensionsView:
    """Give every cuboid of the track the dimensions of the source cuboid.

    Raises:
        NotFoundError: If the sequence does not belong to the dataset.
    """
    write_guard.check_samples(action=Action.ANNOTATION_WRITE, sample_ids=[path.sequence_id])
    view = recording_service.apply_track_dimensions(
        session=session,
        dataset_id=path.dataset_id,
        sequence_id=path.sequence_id,
        track_id=path.track_id,
        source_annotation_id=body.source_annotation_id,
        annotation_source_id=body.annotation_source_id,
    )
    if view is None:
        raise NotFoundError(
            f"MCAP sequence {path.sequence_id} not found in dataset {path.dataset_id}."
        )
    annotation_listener.notify_annotations(
        listener=listener,
        session=session,
        annotation_ids=[
            new.annotation_id
            for old, new in zip(view.before, view.after, strict=True)
            if old != new
        ],
    )
    return view
