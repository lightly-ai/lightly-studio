"""Route that writes a snapshot of an object track's cuboids back."""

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
from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.resolvers import annotation_resolver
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
    path: SequenceTrackPathDep,
    body: RestoreTrackCuboidsInput,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> RestoreTrackCuboidsView:
    """Set the track's cuboids to the geometry of a snapshot.

    Use this endpoint only for the undo and the redo of an apply of track dimensions. The last
    write wins: it overwrites the geometry, the frame ID and the interpolated flag, also when a
    cuboid changed after the snapshot, for example by the edit of another user.

    Raises:
        NotFoundError: If the sequence does not belong to the dataset.
    """
    write_guard.check_samples(action=Action.ANNOTATION_WRITE, sample_ids=[path.sequence_id])
    restored = recording_service.restore_track_cuboids(
        session=session,
        dataset_id=path.dataset_id,
        sequence_id=path.sequence_id,
        track_id=path.track_id,
        annotation_source_id=body.annotation_source_id,
        cuboids=body.cuboids,
    )
    if restored is None:
        raise NotFoundError(
            f"MCAP sequence {path.sequence_id} not found in dataset {path.dataset_id}."
        )
    if restored > 0 and annotation_listener.listens(listener=listener):
        # The service can restore a recreated cuboid that has none of the snapshot IDs, so
        # this reports the ticks of all cuboids of the track.
        tick_ids = annotation_resolver.get_parent_sample_ids_by_object_track_id(
            session=session,
            object_track_id=path.track_id,
            annotation_collection_id=body.annotation_source_id,
            sequence_id=path.sequence_id,
        )
        annotation_listener.notify(listener=listener, session=session, sample_ids=tick_ids)
    return RestoreTrackCuboidsView(restored_count=restored)
