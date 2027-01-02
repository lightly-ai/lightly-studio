"""API routes for collection videos."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field

from lightly_studio.api.routes.api.validators import Paginated, PaginatedWithCursor
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models import sort
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.sort import VideoSortFieldExpr
from lightly_studio.models.unannotated_sample_count import UnannotatedSampleCount
from lightly_studio.models.video import VideoFieldsBoundsView, VideoView, VideoViewsWithCount
from lightly_studio.resolvers import video_resolver
from lightly_studio.resolvers.video_resolver.count_video_frame_annotations_by_collection import (
    CountAnnotationsView,
)
from lightly_studio.resolvers.video_resolver.video_filter import VideoFilter
from lightly_studio.services import attribute_service

video_router = APIRouter(tags=["video"])


class VideoFieldsBoundsBody(BaseModel):
    """The body to retrieve the fields bounds."""

    annotations_frames_labels_id: list[UUID] | None = None


class ReadVideosRequest(BaseModel):
    """Request body for reading videos."""

    filter: VideoFilter | None = Field(None, description="Filter parameters for videos")
    text_embedding: list[float] | None = Field(None, description="Text embedding to search for")
    sort_by: list[VideoSortFieldExpr] | None = Field(
        None, description="Sort expressions for ordering"
    )


class ReadVideoSampleIdsRequest(BaseModel):
    """Request body for reading matching video sample ids."""

    filter: VideoFilter | None = Field(None, description="Filter parameters for videos")


class ReadVideoCountAnnotationsRequest(BaseModel):
    """Request body for reading video annotations counter."""

    filter: VideoFilter | None = Field(
        None, description="Filter parameters for video annotations counter"
    )
    annotation_type: AnnotationType | None = Field(
        None,
        description="Restrict counts to a single annotation type (e.g. classification).",
    )


@video_router.post(
    "/collections/{collection_id}/video/annotations/count",
    response_model=list[CountAnnotationsView],
)
def count_video_frame_annotations_by_video_collection(
    session: SessionDep,
    collection_id: Annotated[UUID, Path(title="collection Id")],
    body: ReadVideoCountAnnotationsRequest,
) -> list[CountAnnotationsView]:
    """Retrieve a list of annotations along with total count and filtered count.

    Args:
        session: The database session.
        collection_id: The ID of the collection to count annotations for.
        body: The body containing filters.

    Returns:
        A list of annotations and counters.
    """
    return video_resolver.count_video_frame_annotations_by_video_collection(
        session=session,
        collection_id=collection_id,
        filters=body.filter,
        annotation_type=body.annotation_type,
    )


class ReadCountUnannotatedVideosRequest(BaseModel):
    """Request body for counting the videos without annotations."""

    filter: VideoFilter | None = None


@video_router.post("/collections/{collection_id}/video/unannotated/count")
def count_unannotated_videos(
    session: SessionDep,
    collection_id: Annotated[UUID, Path(title="collection Id")],
    body: ReadCountUnannotatedVideosRequest,
) -> UnannotatedSampleCount:
    """Count the videos without annotations, in total and for the filter."""
    return video_resolver.count_unannotated_videos(
        session=session, collection_id=collection_id, video_filter=body.filter
    )


@video_router.post("/collections/{collection_id}/video/", response_model=VideoViewsWithCount)
def get_all_videos(
    session: SessionDep,
    collection_id: Annotated[UUID, Path(title="collection Id")],
    pagination: Annotated[PaginatedWithCursor, Depends()],
    body: ReadVideosRequest,
) -> VideoViewsWithCount:
    """Retrieve a list of all videos for a given collection ID with pagination.

    Args:
        session: The database session.
        collection_id: The ID of the collection to retrieve videos for.
        pagination: Pagination parameters including offset and limit.
        body: The body containing filters.

    Returns:
        A list of videos along with the total count.
    """
    order_by = (
        [sort.sort_field_expr_to_order_by(expr) for expr in body.sort_by] if body.sort_by else None
    )
    return video_resolver.get_all_by_collection_id(
        session=session,
        collection_id=collection_id,
        pagination=Paginated(offset=pagination.offset, limit=pagination.limit),
        filters=body.filter,
        text_embedding=body.text_embedding,
        order_by=order_by,
    )


@video_router.post("/collections/{collection_id}/video/sample_ids", response_model=list[UUID])
def get_video_sample_ids(
    session: SessionDep,
    collection_id: Annotated[UUID, Path(title="collection Id")],
    body: ReadVideoSampleIdsRequest,
) -> list[UUID]:
    """Retrieve all sample ids of videos matching the given filters."""
    return list(
        video_resolver.get_sample_ids(
            session=session,
            collection_id=collection_id,
            filters=body.filter,
        )
    )


@video_router.get("/videos/{sample_id}", response_model=VideoView)
def get_video_by_id(
    session: SessionDep,
    sample_id: Annotated[UUID, Path(title="Sample ID")],
) -> VideoView:
    """Retrieve a video for a given collection ID by its ID.

    Args:
        session: The database session.
        sample_id: The ID of the video to retrieve.

    Returns:
        A video object.

    Raises:
        NotFoundError: If the video does not exist.
    """
    view = video_resolver.get_view_by_id(session=session, sample_id=sample_id)
    if view is None:
        raise NotFoundError(f"Video {sample_id} does not exist.")
    annotations = attribute_service.add_values_to_views(
        session=session, annotations=view.sample.annotations
    )
    return view.model_copy(
        update={"sample": view.sample.model_copy(update={"annotations": annotations})}
    )


@video_router.post(
    "/collections/{collection_id}/video/bounds", response_model=VideoFieldsBoundsView | None
)
def get_fields_bounds(
    session: SessionDep,
    collection_id: Annotated[UUID, Path(title="collection Id")],
    body: VideoFieldsBoundsBody,
) -> VideoFieldsBoundsView | None:
    """Retrieve the fields bounds for a given collection ID by its ID.

    Args:
        session: The database session.
        collection_id: The ID of the collection to retrieve videos bounds.
        body: The body containg the filters.

    Returns:
        A video fields bounds object.
    """
    return video_resolver.get_table_fields_bounds(
        collection_id=collection_id,
        session=session,
        annotations_frames_labels_id=body.annotations_frames_labels_id,
    )
