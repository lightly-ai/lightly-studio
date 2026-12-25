"""API routes for dataset object tracks."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path

from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.annotation_listener import AnnotationListenerDep
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.annotation.object_track import (
    ObjectTrackUpdate,
    TrackWithClassNameView,
)
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from lightly_studio.services import object_track_service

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
def update_parent_track(  # noqa: PLR0913
    session: SessionDep,
    dataset_id: Annotated[UUID, Path(title="Dataset ID")],
    track_id: Annotated[UUID, Path(title="Track ID")],
    body: ObjectTrackUpdate,
    listener: AnnotationListenerDep,
    write_guard: SampleWriteGuardDep,
) -> TrackWithClassNameView:
    """Update an object track's parent relationship."""
    write_guard.check_object_track_tree(object_track_id=track_id)
    track = object_track_service.update_parent_track(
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
    # A parent change replaces the track, its descendants and moves their annotations.
    is_replaced = track.object_track_id != track_id
    if is_replaced and annotation_listener.listens(listener=listener):
        moved_track_ids = {track.object_track_id} | object_track_resolver.get_descendant_ids(
            session=session, object_track_id=track.object_track_id
        )
        annotation_listener.notify(
            listener=listener,
            session=session,
            sample_ids=annotation_resolver.get_parent_sample_ids_by_object_track_ids(
                session=session, object_track_ids=moved_track_ids
            ),
        )
    return track_view
