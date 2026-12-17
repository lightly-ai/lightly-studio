"""Decoding of single video frames."""

from __future__ import annotations

import itertools
import threading
from collections import OrderedDict
from contextlib import ExitStack
from dataclasses import dataclass
from typing import cast

import av
import fsspec
import numpy as np
from av.container import InputContainer
from av.video.frame import VideoFrame
from PIL import Image

# Containers are thread-local because seeking and decoding mutate their state.
_thread_local = threading.local()
_CONTAINER_CACHE_SIZE = 4
_QUARTER_TURN_ROTATIONS_DEG = (90, 270)


@dataclass(frozen=True)
class _CloudReadOptions:
    """How a file in cloud storage is read, as `fs.open` options."""

    block_size: int
    cache_type: str
    max_blocks: int


# A read of single frames seeks, so small blocks keep each read short.
_SPARSE_CLOUD_READ = _CloudReadOptions(
    block_size=256 * 2**10, cache_type="blockcache", max_blocks=4
)
# A read in order needs few large requests. The next block loads during the decode.
_SEQUENTIAL_CLOUD_READ = _CloudReadOptions(
    block_size=4 * 2**20, cache_type="background", max_blocks=2
)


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
    video decodes faster. For a one-off read, use `decode_frame_uncached`.

    Args:
        video_path: Local or cloud path of the video.
        frame_number: Index of the frame in presentation order. Used if the timestamp does not
            match.
        frame_timestamp_pts: Presentation timestamp of the frame, or -1 if unknown.
        rotation_deg: Rotation of the encoded frame: 0, 90, 180, or 270.

    Raises:
        ValueError: If the video has no video stream or no frame at `frame_number`.
        av.FFmpegError: If the video cannot be decoded.
        OSError: If the video file cannot be read.
    """
    frame = None
    if frame_timestamp_pts != -1:
        frame = _seek_frame_by_pts(
            container=_get_cached_container(video_path=video_path),
            frame_timestamp_pts=frame_timestamp_pts,
        )
    if frame is None:
        # A reopened container starts with a reset decoder state
        frame = _decode_frame_by_index(
            container=_get_cached_container(video_path=video_path, reset=True),
            frame_number=frame_number,
        )
    return _to_display_image(frame=frame, rotation_deg=rotation_deg)


def decode_frame_uncached(
    video_path: str,
    frame_number: int,
    frame_timestamp_pts: int,
    rotation_deg: int,
) -> Image.Image:
    """Returns one frame of a video as an RGB image in display orientation.

    Closes the video before it returns. Use it for a one-off read on a thread pool that does
    not stream frames, so that the pool keeps no video open.

    Args:
        video_path: Local or cloud path of the video.
        frame_number: Index of the frame in presentation order. Used if the timestamp does not
            match.
        frame_timestamp_pts: Presentation timestamp of the frame, or -1 if unknown.
        rotation_deg: Rotation of the encoded frame: 0, 90, 180, or 270.

    Raises:
        ValueError: If the video has no video stream or no frame at `frame_number`.
        av.FFmpegError: If the video cannot be decoded.
        OSError: If the video file cannot be read.
    """
    with ExitStack() as resources:
        frame = None
        if frame_timestamp_pts != -1:
            frame = _seek_frame_by_pts(
                container=open_container(video_path=video_path, resources=resources),
                frame_timestamp_pts=frame_timestamp_pts,
            )
        if frame is None:
            # A new container starts with a reset decoder state
            frame = _decode_frame_by_index(
                container=open_container(video_path=video_path, resources=resources),
                frame_number=frame_number,
            )
        # Converts before the container closes, because the frame belongs to its decoder
        return _to_display_image(frame=frame, rotation_deg=rotation_deg)


def open_container(video_path: str, resources: ExitStack) -> InputContainer:
    """Opens a video to read single frames. `resources` closes the file and the container.

    Raises:
        ValueError: If the video has no video stream.
    """
    return _open_container(
        video_path=video_path, resources=resources, cloud_read=_SPARSE_CLOUD_READ
    )


def open_container_for_sequential_read(video_path: str, resources: ExitStack) -> InputContainer:
    """Opens a video to read it in order. `resources` closes the file and the container.

    Raises:
        ValueError: If the video has no video stream.
    """
    return _open_container(
        video_path=video_path, resources=resources, cloud_read=_SEQUENTIAL_CLOUD_READ
    )


def _open_container(
    video_path: str, resources: ExitStack, cloud_read: _CloudReadOptions
) -> InputContainer:
    fs, fs_path = fsspec.core.url_to_fs(url=video_path)
    if fsspec.utils.get_protocol(video_path) in {"s3", "gs", "gcs"}:
        file = resources.enter_context(
            fs.open(
                path=fs_path,
                mode="rb",
                block_size=cloud_read.block_size,
                cache_type=cloud_read.cache_type,
                cache_options={"maxblocks": cloud_read.max_blocks},
            )
        )
    else:
        file = resources.enter_context(fs.open(path=fs_path, mode="rb"))
    container = cast(InputContainer, resources.enter_context(av.open(file=file, mode="r")))
    if not container.streams.video:
        raise ValueError(f"No video stream in {video_path}")
    return container


def get_frame_rotation_deg(frame: VideoFrame) -> int:
    """Get the rotation metadata from a video frame.

    Reads DISPLAYMATRIX side data to determine rotation.

    Args:
        frame: A decoded video frame.

    Returns:
        The rotation in degrees. Valid values are 0, 90, 180, 270.
    """
    matrix_data = frame.side_data.get("DISPLAYMATRIX")
    if matrix_data is None:
        return 0
    buffer = cast(bytes, matrix_data)
    matrix = np.frombuffer(buffer=buffer, dtype=np.int32).reshape((3, 3))

    # The top left 2x2 sub-matrix has four possible configurations. The rotation can be
    # determined from the first two values.
    #
    #  0        90       180      270
    #  x  0     0 -x    -x  0     0  x
    #  0  x     x  0     0 -x    -x  0
    if matrix[0, 0] > 0:
        return 0
    if matrix[0, 0] < 0:
        return 180
    if matrix[0, 1] < 0:
        return 90
    return 270


def _seek_frame_by_pts(container: InputContainer, frame_timestamp_pts: int) -> VideoFrame | None:
    """Returns the frame with the presentation timestamp, or None if no frame has it."""
    stream = container.streams.video[0]
    try:
        container.seek(frame_timestamp_pts, stream=stream, backward=True, any_frame=False)
        frames_up_to_pts = itertools.takewhile(
            lambda frame: frame.pts is None or frame.pts <= frame_timestamp_pts,
            container.decode(stream),
        )
        return next((frame for frame in frames_up_to_pts if frame.pts == frame_timestamp_pts), None)
    except av.FFmpegError:
        # Some containers cannot seek
        return None


def _decode_frame_by_index(container: InputContainer, frame_number: int) -> VideoFrame:
    """Decodes the video from the start and returns the frame at `frame_number`.

    Raises:
        ValueError: If the video has no frame at `frame_number`.
    """
    for index, frame in enumerate(container.decode(video=0)):
        if index == frame_number:
            return frame
    raise ValueError(f"No frame at index {frame_number}")


def _to_display_image(frame: VideoFrame, rotation_deg: int) -> Image.Image:
    image = Image.fromarray(frame.to_ndarray(format="rgb24"))
    if rotation_deg:
        image = image.rotate(angle=rotation_deg, expand=True)
    return image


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

    with ExitStack() as resources:
        container = open_container(video_path=video_path, resources=resources)
        cache[video_path] = (container, resources.pop_all())
    while len(cache) > _CONTAINER_CACHE_SIZE:
        _, (_, old_resources) = cache.popitem(last=False)
        old_resources.close()
    return container
