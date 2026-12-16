"""Creation of provider images from image and video frame samples."""

from __future__ import annotations

import functools
import io
from pathlib import PurePath
from uuid import UUID

import av
import fsspec
from sqlmodel import Session

from lightly_studio.assisted_labeling.provider import ProviderImage
from lightly_studio.core.video import frame_decoding
from lightly_studio.dataset import http_errors
from lightly_studio.errors import MediaFileAccessError, NotFoundError, UnknownImageSizeError
from lightly_studio.models.image import ImageTable
from lightly_studio.models.video import VideoFrameTable
from lightly_studio.resolvers import image_resolver, video_frame_resolver

FRAME_JPEG_QUALITY = 95


def load_provider_image(session: Session, collection_id: UUID, sample_id: UUID) -> ProviderImage:
    """Returns the provider image of an image sample or a video frame sample.

    The image file or the video frame is read only when the provider calls `read_bytes`.

    Raises:
        NotFoundError: If the collection has no image or video frame with the sample ID.
        UnknownImageSizeError: If the image or the video has no known size.
    """
    image = image_resolver.get_by_id(session=session, sample_id=sample_id)
    if image is not None and image.sample.collection_id == collection_id:
        return _load_image(image=image)
    frame = video_frame_resolver.get_by_id(session=session, sample_id=sample_id)
    if frame is not None and frame.sample.collection_id == collection_id:
        return _load_video_frame(frame=frame)
    raise NotFoundError(f"Collection {collection_id} has no image or video frame {sample_id}.")


def _load_image(image: ImageTable) -> ProviderImage:
    if image.width <= 0 or image.height <= 0:
        raise UnknownImageSizeError(f"Image {image.sample_id} has no known size.")
    return ProviderImage(
        sample_id=image.sample_id,
        width=image.width,
        height=image.height,
        file_name=image.file_name,
        read_bytes=functools.partial(_read_file, file_path=image.file_path_abs),
    )


def _load_video_frame(frame: VideoFrameTable) -> ProviderImage:
    video = frame.video
    if video.width <= 0 or video.height <= 0:
        raise UnknownImageSizeError(f"Video {video.sample_id} has no known size.")
    width, height = frame_decoding.get_display_size(
        width=video.width, height=video.height, rotation_deg=frame.rotation_deg
    )
    return ProviderImage(
        sample_id=frame.sample_id,
        width=width,
        height=height,
        file_name=f"{PurePath(video.file_name).stem}_{frame.frame_number}.jpg",
        # Plain values, because the session closes before the provider reads the frame
        read_bytes=functools.partial(
            _read_video_frame,
            video_path=video.file_path_abs,
            frame_number=frame.frame_number,
            frame_timestamp_pts=frame.frame_timestamp_pts,
            rotation_deg=frame.rotation_deg,
        ),
    )


def _read_file(file_path: str) -> bytes:
    """Reads a local or cloud file.

    Raises:
        MediaFileAccessError: If the file cannot be read.
    """
    filesystem, path = fsspec.core.url_to_fs(url=file_path)
    try:
        with http_errors.http_errors_as_os_errors():
            # The HTTP file system has a different name for the `path` argument
            return bytes(filesystem.cat_file(path))
    except OSError as exc:
        raise MediaFileAccessError(f"The image file '{file_path}' could not be read.") from exc


def _read_video_frame(
    video_path: str, frame_number: int, frame_timestamp_pts: int, rotation_deg: int
) -> bytes:
    """Decodes a video frame and returns it as a JPEG file.

    Raises:
        MediaFileAccessError: If the frame cannot be read from the video.
    """
    try:
        image = frame_decoding.decode_frame_uncached(
            video_path=video_path,
            frame_number=frame_number,
            frame_timestamp_pts=frame_timestamp_pts,
            rotation_deg=rotation_deg,
        )
    except (OSError, ValueError, av.FFmpegError) as exc:
        raise MediaFileAccessError(
            f"Frame {frame_number} of the video '{video_path}' could not be read."
        ) from exc
    buffer = io.BytesIO()
    image.save(fp=buffer, format="JPEG", quality=FRAME_JPEG_QUALITY)
    return buffer.getvalue()
