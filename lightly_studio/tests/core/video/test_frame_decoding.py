from __future__ import annotations

import io
import wave
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path
from typing import cast

import av
import fsspec
import numpy as np
import pytest
from av.video.stream import VideoStream
from pytest_mock import MockerFixture

from lightly_studio.core.video import frame_decoding

_DECODE_CASES = [
    (2, 220, 80),
    # The timestamp of frame 1 wins over the frame number
    (2, 140, 40),
    (2, -1, 80),
    # No frame has this timestamp, so the frame number selects the frame
    (2, 221, 80),
]


@pytest.fixture(autouse=True)
def clear_container_cache() -> Iterator[None]:
    yield
    cache = getattr(frame_decoding._thread_local, "container_cache", {})
    for _, resources in cache.values():
        resources.close()
    cache.clear()


@pytest.fixture
def variable_rate_video(tmp_path: Path) -> Path:
    path = tmp_path / "variable.mkv"
    with av.open(str(path), mode="w") as container:
        stream = cast(VideoStream, container.add_stream("ffv1", rate=25))
        stream.width, stream.height = 32, 16
        stream.pix_fmt = "bgr0"
        stream.time_base = Fraction(1, 1000)
        stream.codec_context.time_base = Fraction(1, 1000)
        for index, pts in enumerate([100, 140, 220, 260, 400]):
            pixels = np.full((16, 32, 3), index * 40, dtype=np.uint8)
            pixels[:8, :16] = (255, 0, 0)
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts, frame.time_base = pts, Fraction(1, 1000)
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
    return path


@pytest.mark.parametrize(
    ("rotation_deg", "expected_size"),
    [(0, (64, 32)), (90, (32, 64)), (180, (64, 32)), (270, (32, 64))],
)
def test_get_display_size(rotation_deg: int, expected_size: tuple[int, int]) -> None:
    assert (
        frame_decoding.get_display_size(width=64, height=32, rotation_deg=rotation_deg)
        == expected_size
    )


@pytest.mark.parametrize(("frame_number", "pts", "expected_gray"), _DECODE_CASES)
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_decode_frame(
    variable_rate_video: Path, frame_number: int, pts: int, expected_gray: int, rotation: int
) -> None:
    image = frame_decoding.decode_frame(
        video_path=str(variable_rate_video),
        frame_number=frame_number,
        frame_timestamp_pts=pts,
        rotation_deg=rotation,
    )
    expected = np.full((16, 32, 3), expected_gray, dtype=np.uint8)
    expected[:8, :16] = (255, 0, 0)
    np.testing.assert_array_equal(np.asarray(image), np.rot90(expected, k=rotation // 90))


@pytest.mark.parametrize(("frame_number", "pts", "expected_gray"), _DECODE_CASES)
def test_decode_frame_uncached(
    variable_rate_video: Path, frame_number: int, pts: int, expected_gray: int
) -> None:
    image = frame_decoding.decode_frame_uncached(
        video_path=str(variable_rate_video),
        frame_number=frame_number,
        frame_timestamp_pts=pts,
        rotation_deg=90,
    )
    expected = np.full((16, 32, 3), expected_gray, dtype=np.uint8)
    expected[:8, :16] = (255, 0, 0)
    np.testing.assert_array_equal(np.asarray(image), np.rot90(expected))


def test_decode_frame_uncached__no_video_stream(tmp_path: Path) -> None:
    audio_path = tmp_path / "audio.wav"
    with wave.open(str(audio_path), mode="wb") as audio_file:
        audio_file.setnchannels(1)
        audio_file.setsampwidth(2)
        audio_file.setframerate(8000)
        audio_file.writeframes(bytes(16000))

    # The message has no file path, because error tracking can report it.
    with pytest.raises(ValueError, match=r"^The file has no video stream\.$"):
        frame_decoding.decode_frame_uncached(
            video_path=str(audio_path), frame_number=0, frame_timestamp_pts=-1, rotation_deg=0
        )


@pytest.mark.parametrize("pts", [140, 221])
def test_decode_frame_uncached__closes_files(
    variable_rate_video: Path, mocker: MockerFixture, pts: int
) -> None:
    fs = fsspec.filesystem("memory")
    mocker.patch.object(fsspec.core, "url_to_fs", return_value=(fs, "video"))
    files = [io.BytesIO(variable_rate_video.read_bytes()) for _ in range(2)]
    open_file = mocker.patch.object(fs, "open", side_effect=files)
    get_cached_container = mocker.spy(frame_decoding, "_get_cached_container")

    frame_decoding.decode_frame_uncached(
        video_path="video", frame_number=2, frame_timestamp_pts=pts, rotation_deg=0
    )

    assert open_file.call_count >= 1
    assert all(file.closed for file in files[: open_file.call_count])
    get_cached_container.assert_not_called()


@pytest.mark.parametrize("reset", [False, True])
def test_get_cached_container__closes_files(
    variable_rate_video: Path,
    mocker: MockerFixture,
    reset: bool,
) -> None:
    fs = fsspec.filesystem("memory")
    mocker.patch.object(fsspec.core, "url_to_fs", return_value=(fs, "video"))
    files = [io.BytesIO(variable_rate_video.read_bytes()) for _ in range(5)]
    open_file = mocker.patch.object(fs, "open", side_effect=files)
    first = frame_decoding._get_cached_container(video_path="gs://first")
    assert frame_decoding._get_cached_container(video_path="gs://first") is first
    open_file.assert_called_once_with(
        path="video",
        mode="rb",
        block_size=256 * 2**10,
        cache_type="blockcache",
        cache_options={"maxblocks": 4},
    )
    if reset:
        frame_decoding._get_cached_container(video_path="gs://first", reset=True)
    else:
        for index in range(4):
            frame_decoding._get_cached_container(video_path=str(index))
    assert files[0].closed
    with pytest.raises((AssertionError, ValueError), match=r"not open|closed"):
        next(first.decode(video=0))


def test_get_cached_container__failed_open_closes_file(mocker: MockerFixture) -> None:
    fs = fsspec.filesystem("memory")
    file = io.BytesIO(b"not a video")
    mocker.patch.object(fsspec.core, "url_to_fs", return_value=(fs, "broken"))
    mocker.patch.object(fs, "open", return_value=file)
    with pytest.raises(av.FFmpegError):
        frame_decoding._get_cached_container(video_path="broken")
    assert file.closed
