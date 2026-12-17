from __future__ import annotations

import io
from collections.abc import Iterator
from contextlib import ExitStack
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


def test_open_container_for_sequential_read(
    variable_rate_video: Path, mocker: MockerFixture
) -> None:
    fs = fsspec.filesystem("memory")
    mocker.patch.object(fsspec.core, "url_to_fs", return_value=(fs, "video"))
    open_file = mocker.patch.object(
        fs, "open", return_value=io.BytesIO(variable_rate_video.read_bytes())
    )

    with ExitStack() as resources:
        container = frame_decoding.open_container_for_sequential_read(
            video_path="gs://video", resources=resources
        )
        assert len(container.streams.video) == 1

    # Large blocks, and the next block loads in the background
    open_file.assert_called_once_with(
        path="video",
        mode="rb",
        block_size=4 * 2**20,
        cache_type="background",
        cache_options={"maxblocks": 2},
    )


@pytest.mark.parametrize(
    ("top_left_matrix", "expected_rotation_deg"),
    [
        ([[65536, 0], [0, 65536]], 0),
        ([[0, -65536], [65536, 0]], 90),
        ([[-65536, 0], [0, -65536]], 180),
        ([[0, 65536], [-65536, 0]], 270),
    ],
)
def test_get_frame_rotation_deg(
    mocker: MockerFixture, top_left_matrix: list[list[int]], expected_rotation_deg: int
) -> None:
    matrix = np.zeros((3, 3), dtype=np.int32)
    matrix[:2, :2] = top_left_matrix
    matrix[2, 2] = 1 << 30
    frame = mocker.MagicMock(side_data={"DISPLAYMATRIX": matrix.tobytes()})

    assert frame_decoding.get_frame_rotation_deg(frame=frame) == expected_rotation_deg


def test_get_frame_rotation_deg__no_display_matrix(mocker: MockerFixture) -> None:
    frame = mocker.MagicMock(side_data={})

    assert frame_decoding.get_frame_rotation_deg(frame=frame) == 0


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
