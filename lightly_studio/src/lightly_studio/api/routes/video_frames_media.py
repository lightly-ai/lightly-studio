"""API routes for streaming video frames."""

from __future__ import annotations

import asyncio
import io
import logging
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

import av
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel

from lightly_studio.core.video import frame_decoding
from lightly_studio.database import db_manager
from lightly_studio.errors import MediaFileAccessError, NotFoundError
from lightly_studio.models.settings import GridViewThumbnailQualityType
from lightly_studio.resolvers import video_frame_resolver
from lightly_studio.utils import executor

logger = logging.getLogger(__name__)

frames_router = APIRouter(prefix="/frames/media", tags=["frames streaming"])

JPEG_QUALITY = 75


@dataclass(frozen=True)
class FrameTransformOptions:
    """Controls transport-level frame resizing and encoding."""

    quality: GridViewThumbnailQualityType
    max_width: int | None
    max_height: int | None


class FrameTransformQuery(BaseModel):
    """Query parameters for frame transport quality."""

    quality: GridViewThumbnailQualityType = GridViewThumbnailQualityType.RAW
    max_width: int | None = Query(default=None, ge=1, le=4096)
    max_height: int | None = Query(default=None, ge=1, le=4096)


def _process_video_frame(
    video_path: str,
    frame_number: int,
    frame_timestamp_pts: int,
    rotation_deg: int,
    transform: FrameTransformOptions,
) -> tuple[bytes, str]:
    """Decode, counter-rotate, resize and encode a frame in the media worker pool."""
    image = frame_decoding.decode_frame(
        video_path=video_path,
        frame_number=frame_number,
        frame_timestamp_pts=frame_timestamp_pts,
        rotation_deg=rotation_deg,
    )
    buffer = io.BytesIO()
    if transform.quality == GridViewThumbnailQualityType.HIGH:
        image = _resize_frame(
            image=image,
            max_width=transform.max_width,
            max_height=transform.max_height,
        )
        image.save(buffer, format="JPEG", quality=JPEG_QUALITY, subsampling=2)
        media_type = "image/jpeg"
    else:
        image.save(buffer, format="PNG")
        media_type = "image/png"
    return buffer.getvalue(), media_type


def _resize_frame(
    image: Image.Image,
    max_width: int | None,
    max_height: int | None,
) -> Image.Image:
    """Resize a frame while preserving aspect ratio and avoiding upscaling."""
    scale = min(
        (max_width or image.width) / image.width, (max_height or image.height) / image.height, 1
    )
    if scale == 1:
        return image
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size=size, resample=Image.Resampling.BOX)


@frames_router.get("/{sample_id}")
async def stream_frame(
    sample_id: UUID,
    transform_query: Annotated[FrameTransformQuery, Depends(FrameTransformQuery)],
) -> Response:
    """Serve a single video frame as PNG/JPEG.

    Args:
        sample_id: The UUID of the video frame sample.
        transform_query: Transport-level query parameters for frame encoding.

    Raises:
        NotFoundError: If no video frame has the sample ID.
        MediaFileAccessError: If the video file cannot be read.
        ValueError: If `quality=high` has no size bounds, or the frame cannot be decoded.
    """
    # Avoid SessionDep here: FastAPI runs its sync-generator dependency on
    # Starlette's threadpool, exhausting threadpool slots under load. Manage
    # the session inline and close it before frame extraction.
    with db_manager.session() as sess:
        video_frame = video_frame_resolver.get_by_id(session=sess, sample_id=sample_id)
        if video_frame is None:
            raise NotFoundError(f"Video frame {sample_id} not found.")
        video_path = video_frame.video.file_path_abs
        frame_number = video_frame.frame_number
        frame_timestamp_pts = video_frame.frame_timestamp_pts
        rotation_deg = video_frame.rotation_deg
    if (
        transform_query.quality == GridViewThumbnailQualityType.HIGH
        and transform_query.max_width is None
        and transform_query.max_height is None
    ):
        raise ValueError("max_width or max_height is required when quality=high")
    transform = FrameTransformOptions(
        quality=transform_query.quality,
        max_width=transform_query.max_width,
        max_height=transform_query.max_height,
    )

    # Run CPU-intensive video processing in thread pool to avoid blocking event loop
    try:
        buffer, media_type = await asyncio.get_running_loop().run_in_executor(
            executor.get_media_executor("video_frame"),
            _process_video_frame,
            video_path,
            frame_number,
            frame_timestamp_pts,
            rotation_deg,
            transform,
        )
    except av.FFmpegError as exc:
        logger.warning("Error decoding a frame of %s: %s", video_path, exc)
        # Error tracking reports a `ValueError`, and the FFmpeg message contains the file path.
        raise ValueError(f"The video frame could not be decoded: {exc.strerror}") from None
    except OSError as exc:
        raise MediaFileAccessError(f"The video file '{video_path}' could not be read.") from exc

    return Response(
        content=buffer,
        media_type=media_type,
        headers={
            "Cache-Control": "public, max-age=3600",
            "Content-Length": str(len(buffer)),
        },
    )
