"""v1 routes to add object tracks, to get free track numbers and to delete empty tracks."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED
from lightly_studio.api.routes.api.v1 import datasets
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.annotation.object_track import (
    MAX_FREE_OBJECT_TRACK_NUMBERS,
    FreeObjectTrackNumbersResponse,
    ObjectTrackCreate,
    ObjectTrackCreateRequest,
    ObjectTrackCreateResponse,
    ObjectTrackDeleteEmptyRequest,
    ObjectTrackDeleteEmptyResponse,
)
from lightly_studio.resolvers import object_track_resolver

object_tracks_router = APIRouter()


@object_tracks_router.post(
    "/object_tracks:create",
    status_code=HTTP_STATUS_CREATED,
    response_model=ObjectTrackCreateResponse,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def v1_create_object_tracks(
    session: SessionDep, request: ObjectTrackCreateRequest
) -> ObjectTrackCreateResponse:
    """Add object tracks. Give status 400 if a parent track is not in the dataset of the track."""
    for dataset_id in {track.dataset_id for track in request.tracks}:
        datasets.validate_dataset_exists(session=session, dataset_id=dataset_id)
    _validate_parent_tracks_in_dataset(session=session, tracks=request.tracks)
    object_track_ids = object_track_resolver.create_many(session=session, tracks=request.tracks)
    return ObjectTrackCreateResponse(object_track_ids=object_track_ids)


@object_tracks_router.get(
    "/datasets/{dataset_id}/free_object_track_numbers",
    response_model=FreeObjectTrackNumbersResponse,
)
def v1_get_free_object_track_numbers(
    session: SessionDep,
    dataset_id: UUID,
    count: Annotated[int, Query(ge=0, le=MAX_FREE_OBJECT_TRACK_NUMBERS)],
) -> FreeObjectTrackNumbersResponse:
    """Get the `count` lowest positive object track numbers that the dataset does not use."""
    datasets.validate_dataset_exists(session=session, dataset_id=dataset_id)
    numbers = object_track_resolver.get_free_numbers(
        session=session, dataset_id=dataset_id, count=count
    )
    return FreeObjectTrackNumbersResponse(object_track_numbers=numbers)


@object_tracks_router.post(
    "/object_tracks:deleteEmpty",
    response_model=ObjectTrackDeleteEmptyResponse,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def v1_delete_empty_object_tracks(
    session: SessionDep, request: ObjectTrackDeleteEmptyRequest
) -> ObjectTrackDeleteEmptyResponse:
    """Delete the object tracks that have no annotations and no child tracks.

    A parent track that becomes empty is also deleted. IDs that do not exist are ignored.
    """
    deleted_count = object_track_resolver.delete_empty_by_ids(
        session=session, object_track_ids=request.object_track_ids
    )
    return ObjectTrackDeleteEmptyResponse(deleted_count=deleted_count)


def _validate_parent_tracks_in_dataset(
    session: Session, tracks: Sequence[ObjectTrackCreate]
) -> None:
    """Make sure that each parent track exists and is in the dataset of its child track.

    Raises:
        ValueError: If a parent track does not exist or is in a different dataset.
    """
    parent_ids = list(
        dict.fromkeys(
            track.parent_object_track_id
            for track in tracks
            if track.parent_object_track_id is not None
        )
    )
    if not parent_ids:
        return
    parents = object_track_resolver.get_by_ids(session=session, object_track_ids=parent_ids)
    dataset_id_by_parent_id = {parent.object_track_id: parent.dataset_id for parent in parents}
    for track in tracks:
        parent_id = track.parent_object_track_id
        if parent_id is not None and dataset_id_by_parent_id.get(parent_id) != track.dataset_id:
            raise ValueError(
                f"Parent track {parent_id} does not exist or is not in dataset {track.dataset_id}."
            )
