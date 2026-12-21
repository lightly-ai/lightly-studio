"""API routes for dataset object tracks."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from sqlmodel import Session

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import AnnotationListenerDep
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.annotation.object_track import (
    ObjectTrackUpdate,
    TrackWithClassNameView,
)
from lightly_studio.resolvers import annotation_resolver, object_track_resolver

tracks_router = APIRouter(prefix="/datasets/{dataset_id}", tags=["tracks"])


@tracks_router.get(
    "/tracks",
    response_model=list[TrackWithClassNameView],
)
def get_tracks(
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
) -> list[TrackWithClassNameView]:
    """Return all object tracks for a dataset with their annotation class names."""
    return object_track_resolver.get_all_with_class_name_by_dataset_id(
        session=session,
        dataset_id=dataset_id,
    )


@tracks_router.patch(
    "/tracks/{track_id}",
    response_model=TrackWithClassNameView,
    dependencies=[Depends(authorization.require(action=Action.ANNOTATION_WRITE))],
)
def update_parent_track(
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    track_id: Annotated[UUID, Path(title="Track ID")],
    body: ObjectTrackUpdate,
    listener: AnnotationListenerDep,
) -> TrackWithClassNameView:
    """Update an object track's parent relationship."""
    track = object_track_resolver.update_parent_track(
        session=session,
        dataset_id=dataset_id,
        object_track_id=track_id,
        parent_object_track_id=body.parent_object_track_id,
    )

    if track is None:
        raise NotFoundError(f"Track {track_id} not found.")

    track_view = object_track_resolver.get_with_class_name_by_id(
        session=session, object_track_id=track.object_track_id
    )
    if track_view is None:
        raise NotFoundError(f"Track {track_id} not found.")
    if annotation_listener.listens(listener=listener):
        annotation_listener.notify(
            listener=listener,
            session=session,
            sample_ids=_get_subtree_parent_sample_ids(
                session=session, object_track_id=track.object_track_id
            ),
        )
    return track_view


def _get_subtree_parent_sample_ids(session: Session, object_track_id: UUID) -> set[UUID]:
    """Get the parent samples of the annotations of a track and of its descendant tracks.

    A parent change moves the annotations of the track and of its descendants to replacement
    tracks, so `object_track_id` is the ID of the replacement track.
    """
    track_ids = {object_track_id} | object_track_resolver.get_descendant_ids(
        session=session, object_track_id=object_track_id
    )
    return {
        parent_sample_id
        for track_id in track_ids
        for parent_sample_id in annotation_resolver.get_parent_sample_ids_by_object_track_id(
            session=session, object_track_id=track_id
        )
    }
