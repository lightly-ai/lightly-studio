"""Low-resolution preview clips of videos, for hover playback in the grid."""

from __future__ import annotations

import itertools
import os
import uuid
from collections.abc import Iterable, Iterator
from contextlib import ExitStack
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from av.container import InputContainer, OutputContainer
from av.packet import Packet
from av.video.frame import VideoFrame
from av.video.stream import VideoStream

from lightly_studio.core.video import frame_decoding

# A grid tile is at most about 400 CSS pixels, so 480 px stays sharp at a device pixel ratio of 1.
PREVIEW_MAX_SIDE_PX = 480
# A hover rarely lasts longer. A short clip keeps the first, uncached hover fast.
PREVIEW_MAX_SECONDS = 5.0
# Fewer frames make a smaller file and a faster encode. 15 fps is smooth enough in a tile.
PREVIEW_MAX_FPS = 15.0
# Higher CRF values give smaller files. Artifacts at 28 are not visible at tile size.
PREVIEW_CRF = 28
PREVIEW_PRESET = "veryfast"
_PIXEL_FORMAT = "yuv420p"
# The clip has no color range tag, so players read it as limited range. Without this, a
# full-range source keeps its range and loses detail in dark and bright areas.
_COLOR_RANGE = "MPEG"
# Frame times are rounded to the time base and are floats, so they are not exact.
_TIMESTAMP_TOLERANCE_S = 0.001


class _FrameSelection:
    """The frames of the first `PREVIEW_MAX_SECONDS`, at most `PREVIEW_MAX_FPS` per second."""

    def __init__(self, source: InputContainer, source_stream: VideoStream) -> None:
        self._source = source
        self._source_stream = source_stream
        self._is_cut = False

    def __iter__(self) -> Iterator[VideoFrame]:
        min_frame_interval_s = 1 / PREVIEW_MAX_FPS
        first_time_s: float | None = None
        last_selected_time_s: float | None = None
        for frame in self._source.decode(self._source_stream):
            if frame.pts is None or frame.time is None:
                continue
            if first_time_s is None:
                first_time_s = frame.time
            if frame.time - first_time_s >= PREVIEW_MAX_SECONDS - _TIMESTAMP_TOLERANCE_S:
                self._is_cut = True
                return
            is_too_close = (
                last_selected_time_s is not None
                and frame.time - last_selected_time_s
                < min_frame_interval_s - _TIMESTAMP_TOLERANCE_S
            )
            if is_too_close:
                continue
            last_selected_time_s = frame.time
            yield frame

    def get_duration_s(self) -> float | None:
        """Return the duration of the selected part, or `None` if it is not known.

        Call this after the iteration. The duration in the file can be too short for a
        variable frame rate, so it is used only if the file ends before the limit.
        """
        if self._is_cut:
            return PREVIEW_MAX_SECONDS
        stream = self._source_stream
        if stream.duration is not None and stream.time_base is not None:
            source_duration_s = float(stream.duration * stream.time_base)
        elif self._source.duration is not None:
            source_duration_s = self._source.duration / av.time_base
        else:
            return None
        return min(source_duration_s, PREVIEW_MAX_SECONDS)


def generate_preview(video_path: str, output_path: Path) -> None:
    """Write a low-resolution H.264 MP4 clip of the start of a video.

    The clip has the first `PREVIEW_MAX_SECONDS` of the video, at most `PREVIEW_MAX_FPS`
    frames per second, and at most `PREVIEW_MAX_SIDE_PX` pixels on the long side. The
    frames are upright, and each frame keeps the presentation timestamp of its source
    frame, so annotations of the source frames align with the clip. The MP4 index is at
    the start of the file, so a browser can play the clip before it has loaded all of it.
    The last frame stays visible until the end of the video or of `PREVIEW_MAX_SECONDS`.

    The clip is written to a temporary file first, so `output_path` never holds a
    partial clip.

    Args:
        video_path: Local or cloud path of the video.
        output_path: Path of the MP4 file to write.

    Raises:
        ValueError: If the video has no video stream.
        av.FFmpegError: If the video cannot be decoded or the clip cannot be encoded.
        OSError: If the video cannot be read or the clip cannot be written.
    """
    # `preview_cache` finds a stale temporary file by this name.
    temp_path = output_path.with_name(f".{output_path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with ExitStack() as resources:
            source = frame_decoding.open_container_for_sequential_read(
                video_path=video_path, resources=resources
            )
            _encode_preview(source=source, output_path=temp_path)
        os.replace(temp_path, output_path)
    finally:
        temp_path.unlink(missing_ok=True)


def _encode_preview(source: InputContainer, output_path: Path) -> None:
    source_stream = source.streams.video[0]
    source_stream.thread_type = "AUTO"
    if source_stream.time_base is None:
        raise ValueError("The video stream has no time base.")
    selection = _FrameSelection(source=source, source_stream=source_stream)
    frames = iter(selection)
    first_frame = next(frames, None)
    if first_frame is None or first_frame.pts is None:
        raise ValueError("The video has no frames.")

    rotation_deg = frame_decoding.get_frame_rotation_deg(frame=first_frame)
    codec_context = source_stream.codec_context
    # The clip has square pixels. An unknown aspect ratio is `None` or 0.
    pixel_aspect_ratio = source_stream.sample_aspect_ratio or 1
    scaled_width, scaled_height = _scaled_size(
        width=float(codec_context.width * pixel_aspect_ratio), height=codec_context.height
    )
    display_width, display_height = frame_decoding.get_display_size(
        width=scaled_width, height=scaled_height, rotation_deg=rotation_deg
    )
    with av.open(
        str(output_path), mode="w", format="mp4", options={"movflags": "+faststart"}
    ) as output:
        output_stream = _add_preview_stream(
            output=output,
            width=display_width,
            height=display_height,
            time_base=source_stream.time_base,
        )
        preview_frames = (
            _to_preview_frame(
                frame=frame, width=scaled_width, height=scaled_height, rotation_deg=rotation_deg
            )
            for frame in itertools.chain([first_frame], frames)
        )
        last_packet = _mux_all_but_last_packet(
            output=output, output_stream=output_stream, frames=preview_frames
        )
        _extend_last_packet(
            last_packet=last_packet,
            first_pts=first_frame.pts,
            duration_s=selection.get_duration_s(),
            time_base=source_stream.time_base,
        )
        output.mux(last_packet)


def _extend_last_packet(
    last_packet: Packet[VideoStream],
    first_pts: int,
    duration_s: float | None,
    time_base: Fraction,
) -> None:
    """Keep the last frame visible until the end of the clip."""
    # The encoder does not know when the last frame ends and uses a default duration.
    if duration_s is None or last_packet.pts is None:
        return
    end_pts = first_pts + round(duration_s / time_base)
    if end_pts > last_packet.pts:
        last_packet.duration = end_pts - last_packet.pts


def _mux_all_but_last_packet(
    output: OutputContainer, output_stream: VideoStream, frames: Iterable[VideoFrame]
) -> Packet[VideoStream]:
    """Encode the frames, write all packets except the last one, and return the last one."""
    last_packet: Packet[VideoStream] | None = None
    for frame in itertools.chain(frames, [None]):
        for packet in output_stream.encode(frame):
            if last_packet is not None:
                output.mux(last_packet)
            last_packet = packet
    if last_packet is None:
        raise ValueError("The encoder returned no packets.")
    return last_packet


def _add_preview_stream(
    output: OutputContainer, width: int, height: int, time_base: Fraction
) -> VideoStream:
    output_stream = output.add_stream(
        "libx264",
        # Without B-frames, the last packet is the last visible frame. Its duration sets the
        # end of the clip.
        options={"crf": str(PREVIEW_CRF), "preset": PREVIEW_PRESET, "bf": "0"},
    )
    output_stream.width = width
    output_stream.height = height
    output_stream.pix_fmt = _PIXEL_FORMAT
    # The source time base keeps the source timestamps exact.
    output_stream.time_base = time_base
    output_stream.codec_context.time_base = time_base
    return output_stream


def _to_preview_frame(frame: VideoFrame, width: int, height: int, rotation_deg: int) -> VideoFrame:
    """Scale a frame, turn it upright, and keep its timestamp."""
    if rotation_deg:
        pixels = frame.reformat(width=width, height=height, format="rgb24").to_ndarray()
        upright_pixels = np.ascontiguousarray(
            np.rot90(pixels, k=rotation_deg // 90), dtype=np.uint8
        )
        preview_frame = VideoFrame.from_ndarray(upright_pixels, format="rgb24").reformat(
            format=_PIXEL_FORMAT, dst_color_range=_COLOR_RANGE
        )
    else:
        preview_frame = frame.reformat(
            width=width, height=height, format=_PIXEL_FORMAT, dst_color_range=_COLOR_RANGE
        )
    preview_frame.pts = frame.pts
    preview_frame.time_base = frame.time_base
    return preview_frame


def _scaled_size(width: float, height: int) -> tuple[int, int]:
    """Scale down to `PREVIEW_MAX_SIDE_PX` on the long side, to even sizes for H.264."""
    scale = min(1.0, PREVIEW_MAX_SIDE_PX / max(width, height))
    return _to_even(width * scale), _to_even(height * scale)


def _to_even(size: float) -> int:
    return max(2, round(size / 2) * 2)
