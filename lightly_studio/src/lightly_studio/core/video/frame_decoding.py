"""Decoding of single video frames."""

from __future__ import annotations

import threading
from collections import OrderedDict
from contextlib import ExitStack
from typing import cast

import av
import fsspec
from av.container import InputContainer
from av.video.frame import VideoFrame
from PIL import Image

# Containers are thread-local because seeking and decoding mutate their state.
_thread_local = threading.local()
_CONTAINER_CACHE_SIZE = 4
_QUARTER_TURN_ROTATIONS_DEG = (90, 270)


def get_display_size(width: int, height: int, rotation_deg: int) -> tuple[int, int]:
    """Returns the size of a frame in display orientation.

    Args:
        width: Width of the encoded frame in pixels.
        height: Height of the encoded frame in pixels.
        rotation_deg: Rotation of the encoded frame: 0, 90, 180, or 270.

    Returns:
        The width and the height in pixels. A rotation of 90 or 270 swaps them.
    """
    if rotation_deg in _QUARTER_TURN_ROTATIONS_DEG:
        return height, width
    return width, height


def decode_frame(
    video_path: str,
    frame_number: int,
    frame_timestamp_pts: int,
    rotation_deg: int,
) -> Image.Image:
    """Returns one frame of a video as an RGB image in display orientation.

    Keeps the last opened videos of the calling thread open, so the next frame of the same
    video decodes faster.

    Args:
        video_path: Local or cloud path of the video.
        frame_number: Index of the frame in decode order. Used if the timestamp does not match.
        frame_timestamp_pts: Presentation timestamp of the frame, or -1 if unknown.
        rotation_deg: Rotation of the encoded frame: 0, 90, 180, or 270.

    Raises:
        ValueError: If the video has no video stream or no frame at `frame_number`.
        av.FFmpegError: If the video cannot be decoded.
        OSError: If the video file cannot be read.
    """
    frame = _decode_video_frame(
        video_path=video_path,
        frame_number=frame_number,
        frame_timestamp_pts=frame_timestamp_pts,
    )
    image = Image.fromarray(frame.to_ndarray(format="rgb24"))
    if rotation_deg:
        image = image.rotate(angle=rotation_deg, expand=True)
    return image


def _decode_video_frame(
    video_path: str,
    frame_number: int,
    frame_timestamp_pts: int,
) -> VideoFrame:
    """Seek by stored PTS, falling back to the original ordinal if no match exists."""
    if frame_timestamp_pts != -1:
        container = _get_cached_container(video_path=video_path)
        stream = container.streams.video[0]
        try:
            container.seek(frame_timestamp_pts, stream=stream, backward=True, any_frame=False)
            for frame in container.decode(stream):
                if frame.pts == frame_timestamp_pts:
                    return frame
                if frame.pts is not None and frame.pts > frame_timestamp_pts:
                    break
        except av.FFmpegError:
            # Some containers cannot seek; reopening also resets decoder state.
            pass

    container = _get_cached_container(video_path=video_path, reset=True)
    for index, frame in enumerate(container.decode(video=0)):
        if index == frame_number:
            return frame
    raise ValueError(f"No frame at index {frame_number}")


def _get_cached_container(video_path: str, reset: bool = False) -> InputContainer:
    """Reuse a thread-local container; own both the decoder and its underlying file."""
    if not hasattr(_thread_local, "container_cache"):
        _thread_local.container_cache = OrderedDict()
    cache: OrderedDict[str, tuple[InputContainer, ExitStack]] = _thread_local.container_cache
    if video_path in cache:
        container, resources = cache.pop(video_path)
        if not reset:
            cache[video_path] = (container, resources)
            return container
        resources.close()

    fs, fs_path = fsspec.core.url_to_fs(url=video_path)
    with ExitStack() as resources:
        if fsspec.utils.get_protocol(video_path) in {"s3", "gs", "gcs"}:
            # Previews need sparse reads, not large sequential prefetches.
            file = resources.enter_context(
                fs.open(
                    path=fs_path,
                    mode="rb",
                    block_size=256 * 2**10,
                    cache_type="blockcache",
                    cache_options={"maxblocks": 4},
                )
            )
        else:
            file = resources.enter_context(fs.open(path=fs_path, mode="rb"))
        container = cast(InputContainer, resources.enter_context(av.open(file=file, mode="r")))
        if not container.streams.video:
            raise ValueError(f"No video stream in {video_path}")
        cache[video_path] = (container, resources.pop_all())
    while len(cache) > _CONTAINER_CACHE_SIZE:
        _, (_, old_resources) = cache.popitem(last=False)
        old_resources.close()
    return container
