"""Route that sets the extent of an object track on an MCAP sequence."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel
from sqlmodel import Session

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import (
    AnnotationListener,
    AnnotationListenerDep,
)
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import recording_service

extend_sequence_track_router = APIRouter()


class ExtendSequenceTrackInput(BaseModel):
    """The annotation source and the tick range the track should cover."""

    annotation_source_id: UUID
    start_seq_number: int
    end_seq_number: int


class ExtendSequenceTrackView(BaseModel):
    """The ticks that received a new, generated annotation."""

    created_seq_numbers: list[int]


@extend_sequence_track_router.post(
    "/tracks/{track_id}/extend",
    response_model=ExtendSequenceTrackView,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def extend_sequence_track(  # noqa: PLR0913
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    sequence_id: Annotated[UUID, Path(title="Sequence ID")],
    track_id: Annotated[UUID, Path(title="Object track ID")],
    body: ExtendSequenceTrackInput,
    listener: AnnotationListenerDep,
) -> ExtendSequenceTrackView:
    """Set the track to cover a tick range, deleting cuboids outside it.

    Raises:
        NotFoundError: If the sequence does not belong to the dataset.
    """
    # The ticks of the track before the change have the deleted cuboids.
    previous_tick_ids = _get_tick_ids(
        session=session,
        listener=listener,
        sequence_id=sequence_id,
        track_id=track_id,
        annotation_source_id=body.annotation_source_id,
    )
    created = recording_service.extend_sequence_track(
        session=session,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        track_id=track_id,
        annotation_source_id=body.annotation_source_id,
        start_seq_number=body.start_seq_number,
        end_seq_number=body.end_seq_number,
    )
    if created is None:
        raise NotFoundError(f"MCAP sequence {sequence_id} not found in dataset {dataset_id}.")
    tick_ids = _get_tick_ids(
        session=session,
        listener=listener,
        sequence_id=sequence_id,
        track_id=track_id,
        annotation_source_id=body.annotation_source_id,
    )
    annotation_listener.notify(
        listener=listener, session=session, sample_ids=previous_tick_ids | tick_ids
    )
    return ExtendSequenceTrackView(created_seq_numbers=created)


def _get_tick_ids(
    session: Session,
    listener: AnnotationListener,
    sequence_id: UUID,
    track_id: UUID,
    annotation_source_id: UUID,
) -> set[UUID]:
    """Get the ticks of the sequence that have a cuboid of the track in the source.

    Returns an empty set without a query if `listener` does nothing.
    """
    if not annotation_listener.listens(listener=listener):
        return set()
    return annotation_resolver.get_parent_sample_ids_by_object_track_id(
        session=session,
        object_track_id=track_id,
        annotation_collection_id=annotation_source_id,
        sequence_id=sequence_id,
    )
