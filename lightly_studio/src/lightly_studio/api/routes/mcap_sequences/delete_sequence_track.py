"""Route that deletes an object track of an MCAP sequence."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import AnnotationListenerDep
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.mcap_sequences.sequence_track_path import SequenceTrackPathDep
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import recording_service

delete_sequence_track_router = APIRouter()


class DeleteSequenceTrackView(BaseModel):
    """How many cuboids the deleted track had."""

    deleted_annotation_count: int


@delete_sequence_track_router.delete(
    "/tracks/{track_id}",
    response_model=DeleteSequenceTrackView,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def delete_sequence_track(
    session: SessionDep,
    path: SequenceTrackPathDep,
    annotation_source_id: Annotated[UUID, Query(title="Annotation source ID")],
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> DeleteSequenceTrackView:
    """Delete the track's cuboids in one annotation source, and the track once it is empty.

    Raises:
        NotFoundError: If the sequence does not belong to the dataset.
    """
    write_guard.check_samples(action=Action.ANNOTATION_WRITE, sample_ids=[path.sequence_id])
    tick_ids = (
        annotation_resolver.get_parent_sample_ids_by_object_track_id(
            session=session,
            object_track_id=path.track_id,
            annotation_collection_id=annotation_source_id,
            sequence_id=path.sequence_id,
        )
        if annotation_listener.listens(listener=listener)
        else set()
    )
    deleted = recording_service.delete_sequence_track(
        session=session,
        dataset_id=path.dataset_id,
        sequence_id=path.sequence_id,
        track_id=path.track_id,
        annotation_source_id=annotation_source_id,
    )
    if deleted is None:
        raise NotFoundError(
            f"MCAP sequence {path.sequence_id} not found in dataset {path.dataset_id}."
        )
    annotation_listener.notify(listener=listener, session=session, sample_ids=tick_ids)
    return DeleteSequenceTrackView(deleted_annotation_count=deleted)
