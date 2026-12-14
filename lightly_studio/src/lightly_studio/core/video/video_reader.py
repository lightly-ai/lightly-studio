"""PyAV video decoding with a software fallback."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator
from contextlib import suppress
from typing import BinaryIO, TypeVar

import av
from av.codec.context import ThreadType
from av.container import InputContainer
from PIL import Image

_T = TypeVar("_T")


class VideoReader:
    """Decode a video stream from an open local, remote, or in-memory file."""

    def __init__(
        self,
        file: BinaryIO,
        video_channel: int = 0,
        use_hardware_decoder: bool = True,
        num_decode_threads: int | None = None,
    ) -> None:
        """Open the selected stream. The caller owns the file."""
        self._file = file
        self._channel = video_channel
        self._num_decode_threads = num_decode_threads
        hardware = (
            _open_hardware(file=file, video_channel=video_channel) if use_hardware_decoder else None
        )
        self._container = hardware or av.open(file, mode="r")

    @property
    def stream(self) -> av.VideoStream:
        """The selected video stream."""
        return self._container.streams.video[self._channel]

    def close(self) -> None:
        """Release the decoder."""
        self._container.close()

    def decode(self) -> Iterator[av.VideoFrame]:
        """Read the selected stream sequentially, retrying in software if the device fails."""
        return self.decode_with(lambda _, frame: frame)

    def decode_with(self, convert: Callable[[int, av.VideoFrame], _T]) -> Iterator[_T]:
        """Apply a frame conversion before delivery so a failed GPU download can retry on CPU."""
        delivered = 0
        if getattr(self.stream.codec_context, "is_hwaccel", False):
            try:
                for frame in self._container.decode(self.stream):
                    result = convert(delivered, frame)
                    delivered += 1
                    yield result
                return
            except av.FFmpegError:
                self._container.close()
                self._file.seek(0)
                self._container = av.open(self._file, mode="r")

        codec = self.stream.codec_context
        if self._num_decode_threads is not None and codec is not None and not codec.is_open:
            with suppress(av.FFmpegError):
                codec.thread_type = ThreadType.AUTO
                codec.thread_count = self._num_decode_threads
        # A retry must skip frames the caller has already indexed.
        remaining = itertools.islice(self._container.decode(self.stream), delivered, None)
        for index, frame in enumerate(remaining, start=delivered):
            yield convert(index, frame)


def to_rgb_image(frame: av.VideoFrame) -> Image.Image:
    """Convert a decoded frame to RGB, preserving its color range."""
    # Hardware formats have no pixel components. Supply the range before PyAV downloads the frame.
    if not frame.format.components:
        frame = frame.reformat(format="rgb24", src_color_range=frame.color_range)
    return Image.fromarray(frame.to_ndarray(format="rgb24"))


def _open_hardware(file: BinaryIO, video_channel: int) -> InputContainer | None:
    # Keeping frames on the device preserves rotation metadata and avoids a pixel copy.
    hwaccel = getattr(av.codec, "hwaccel", None)
    if not file.seekable() or hwaccel is None or not hasattr(hwaccel.HWAccel, "is_hw_owned"):
        return None

    available = hwaccel.hwdevices_available()
    for device in ("cuda", "videotoolbox"):
        if device not in available:
            continue
        # PyAV raises RuntimeError when no stream supports the device.
        with suppress(av.FFmpegError, RuntimeError):
            accel = hwaccel.HWAccel(device, is_hw_owned=True, allow_software_fallback=False)
            container = av.open(file, mode="r", hwaccel=accel)
            with suppress(IndexError):
                codec = container.streams.video[video_channel].codec_context
                if codec is not None and codec.is_hwaccel:
                    return container
            container.close()
        file.seek(0)
    return None
