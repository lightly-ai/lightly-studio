from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest
from av.video.stream import VideoStream
from pytest_mock import MockerFixture

from lightly_studio.core.video import frame_decoding, preview

SOURCE_WIDTH = 960
SOURCE_HEIGHT = 540
SOURCE_FPS = 30
# Each frame is exactly 512 ticks long.
SOURCE_TIME_BASE = Fraction(1, 15360)
SOURCE_FIRST_PTS = 1000
SOURCE_FRAME_COUNT = 60
MARKER_HEIGHT = 100
MARKER_WIDTH = 200
# Limited-range luma of black and white, as players expect it in H.264
LIMITED_BLACK_Y = 16
LIMITED_WHITE_Y = 235
LUMA_TOLERANCE = 3
# Percentiles inside the black half and the white half of a frame
BLACK_PERCENTILE = 25
WHITE_PERCENTILE = 75
RGB_WHITE = 255
FULL_RANGE_WIDTH = 320
FULL_RANGE_HEIGHT = 240
# Square frames with wide pixels show as a 16:9 video.
ANAMORPHIC_SIDE = 360
ANAMORPHIC_PIXEL_ASPECT_RATIO = Fraction(16, 9)
ANAMORPHIC_PREVIEW_MAX_SIDE_PX = 480
ANAMORPHIC_PREVIEW_HEIGHT = 270
TEST_FPS = 10


@pytest.fixture
def source_video(tmp_path: Path) -> Path:
    """A 2 s video at 30 fps. Its first PTS is not 0, and a red marker is at the top left."""
    path = tmp_path / "source.mp4"
    with av.open(str(path), mode="w") as container:
        stream = container.add_stream("libx264", rate=SOURCE_FPS)
        stream.width, stream.height, stream.pix_fmt = SOURCE_WIDTH, SOURCE_HEIGHT, "yuv420p"
        stream.time_base = SOURCE_TIME_BASE
        for index in range(SOURCE_FRAME_COUNT):
            pixels = np.zeros((SOURCE_HEIGHT, SOURCE_WIDTH, 3), dtype=np.uint8)
            pixels[:MARKER_HEIGHT, :MARKER_WIDTH] = (255, 0, 0)
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts = SOURCE_FIRST_PTS + index * 512
            frame.time_base = SOURCE_TIME_BASE
            container.mux(stream.encode(frame))
        container.mux(stream.encode(None))
    return path


def test_generate_preview(source_video: Path, tmp_path: Path, mocker: MockerFixture) -> None:
    mocker.patch.object(preview, "PREVIEW_MAX_SIDE_PX", 480)
    mocker.patch.object(preview, "PREVIEW_MAX_SECONDS", 1.0)
    mocker.patch.object(preview, "PREVIEW_MAX_FPS", 15.0)
    output_path = tmp_path / "preview.mp4"

    preview.generate_preview(video_path=str(source_video), output_path=output_path)

    source_pts = _read_pts(path=source_video)
    preview_pts = _read_pts(path=output_path)
    # 1 s at 15 of 30 fps: every second source frame
    assert preview_pts == source_pts[0:30:2]
    with av.open(str(output_path)) as container:
        stream = container.streams.video[0]
        assert (stream.codec_context.width, stream.codec_context.height) == (480, 270)
        assert stream.time_base == SOURCE_TIME_BASE
    content = output_path.read_bytes()
    assert content.index(b"moov") < content.index(b"mdat")
    assert list(tmp_path.glob("*.tmp")) == []


@pytest.mark.parametrize(
    ("rotation_deg", "expected_marker_corner"),
    [(90, "bottom_left"), (270, "top_right")],
)
def test_generate_preview__rotated(
    source_video: Path,
    tmp_path: Path,
    mocker: MockerFixture,
    rotation_deg: int,
    expected_marker_corner: str,
) -> None:
    mocker.patch.object(preview, "PREVIEW_MAX_SIDE_PX", 480)
    mocker.patch.object(frame_decoding, "get_frame_rotation_deg", return_value=rotation_deg)
    output_path = tmp_path / "preview.mp4"

    preview.generate_preview(video_path=str(source_video), output_path=output_path)

    with av.open(str(output_path)) as container:
        first_frame = next(container.decode(video=0))
    pixels = first_frame.to_ndarray(format="rgb24")
    assert (pixels.shape[1], pixels.shape[0]) == (270, 480)
    assert _red_corner(pixels=pixels) == expected_marker_corner
    reference = frame_decoding.decode_frame_uncached(
        video_path=str(source_video),
        frame_number=0,
        frame_timestamp_pts=-1,
        rotation_deg=rotation_deg,
    )
    assert _red_corner(pixels=np.asarray(reference)) == expected_marker_corner


def test_generate_preview__non_square_pixels(tmp_path: Path, mocker: MockerFixture) -> None:
    mocker.patch.object(preview, "PREVIEW_MAX_SIDE_PX", ANAMORPHIC_PREVIEW_MAX_SIDE_PX)
    source_path = tmp_path / "source.mp4"
    with av.open(str(source_path), mode="w") as container:
        stream = container.add_stream("libx264", rate=TEST_FPS)
        stream.width, stream.height, stream.pix_fmt = ANAMORPHIC_SIDE, ANAMORPHIC_SIDE, "yuv420p"
        stream.codec_context.sample_aspect_ratio = ANAMORPHIC_PIXEL_ASPECT_RATIO
        pixels = np.zeros((ANAMORPHIC_SIDE, ANAMORPHIC_SIDE, 3), dtype=np.uint8)
        container.mux(stream.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")))
        container.mux(stream.encode(None))
    output_path = tmp_path / "preview.mp4"

    preview.generate_preview(video_path=str(source_path), output_path=output_path)

    with av.open(str(output_path)) as container:
        codec_context = container.streams.video[0].codec_context
        assert (codec_context.width, codec_context.height) == (
            ANAMORPHIC_PREVIEW_MAX_SIDE_PX,
            ANAMORPHIC_PREVIEW_HEIGHT,
        )


# A rotated frame is converted through RGB, an upright frame directly.
@pytest.mark.parametrize("rotation_deg", [0, 90])
def test_generate_preview__full_range(
    tmp_path: Path, mocker: MockerFixture, rotation_deg: int
) -> None:
    mocker.patch.object(frame_decoding, "get_frame_rotation_deg", return_value=rotation_deg)
    source_path = tmp_path / "source.avi"
    # Motion JPEG stores full-range luma: 0 for black and 255 for white.
    with av.open(str(source_path), mode="w") as container:
        stream = container.add_stream("mjpeg", rate=TEST_FPS)
        assert isinstance(stream, VideoStream)
        stream.width, stream.height, stream.pix_fmt = (
            FULL_RANGE_WIDTH,
            FULL_RANGE_HEIGHT,
            "yuvj420p",
        )
        pixels = np.zeros((FULL_RANGE_HEIGHT, FULL_RANGE_WIDTH, 3), dtype=np.uint8)
        pixels[:, FULL_RANGE_WIDTH // 2 :] = RGB_WHITE
        frame = av.VideoFrame.from_ndarray(pixels, format="rgb24").reformat(
            format="yuvj420p", dst_color_range="JPEG"
        )
        container.mux(stream.encode(frame))
        container.mux(stream.encode(None))
    output_path = tmp_path / "preview.mp4"

    preview.generate_preview(video_path=str(source_path), output_path=output_path)

    with av.open(str(output_path)) as container:
        first_frame = next(container.decode(video=0))
    luma = first_frame.to_ndarray()[: first_frame.height]
    # Half of the frame is black and half is white, in any rotation.
    black_y = float(np.percentile(luma, BLACK_PERCENTILE))
    white_y = float(np.percentile(luma, WHITE_PERCENTILE))
    assert black_y == pytest.approx(LIMITED_BLACK_Y, abs=LUMA_TOLERANCE)
    assert white_y == pytest.approx(LIMITED_WHITE_Y, abs=LUMA_TOLERANCE)


@pytest.mark.parametrize("fps", [1, 2, 25])
def test_generate_preview__duration(tmp_path: Path, mocker: MockerFixture, fps: int) -> None:
    mocker.patch.object(preview, "PREVIEW_MAX_SECONDS", 5.0)
    source_path = tmp_path / "source.mp4"
    _write_video(path=source_path, frame_times_s=[i / fps for i in range(7 * fps)], fps=fps)
    output_path = tmp_path / "preview.mp4"

    preview.generate_preview(video_path=str(source_path), output_path=output_path)

    assert _read_duration_s(path=output_path) == pytest.approx(5.0, abs=0.001)


# A Matroska file has a duration only for the file, not for the video stream.
@pytest.mark.parametrize("file_name", ["source.mp4", "source.mkv"])
def test_generate_preview__duration_of_short_video(
    tmp_path: Path, mocker: MockerFixture, file_name: str
) -> None:
    mocker.patch.object(preview, "PREVIEW_MAX_SECONDS", 5.0)
    source_path = tmp_path / file_name
    _write_video(path=source_path, frame_times_s=[i / 10 for i in range(20)], fps=10)
    output_path = tmp_path / "preview.mp4"

    preview.generate_preview(video_path=str(source_path), output_path=output_path)

    assert _read_duration_s(path=output_path) == pytest.approx(2.0, abs=0.001)


def test_generate_preview__duration_of_variable_frame_rate(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(preview, "PREVIEW_MAX_SECONDS", 5.0)
    source_path = tmp_path / "source.mp4"
    _write_video(path=source_path, frame_times_s=[0.0, 0.1, 0.2, 1.5, 1.6, 4.0, 6.0], fps=10)
    output_path = tmp_path / "preview.mp4"

    preview.generate_preview(video_path=str(source_path), output_path=output_path)

    assert _read_pts(path=output_path) == _read_pts(path=source_path)[:6]
    assert _read_duration_s(path=output_path) == pytest.approx(5.0, abs=0.001)


def test_generate_preview__not_a_video(tmp_path: Path) -> None:
    source_path = tmp_path / "source.mp4"
    source_path.write_bytes(b"not a video")
    output_path = tmp_path / "preview.mp4"

    with pytest.raises(av.FFmpegError):
        preview.generate_preview(video_path=str(source_path), output_path=output_path)

    assert not output_path.exists()
    assert list(tmp_path.glob("*.tmp")) == []


def _read_pts(path: Path) -> list[int | None]:
    with av.open(str(path)) as container:
        return [frame.pts for frame in container.decode(video=0)]


def _read_duration_s(path: Path) -> float:
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        assert stream.duration is not None
        assert stream.time_base is not None
        return float(stream.duration * stream.time_base)


def _write_video(path: Path, frame_times_s: Sequence[float], fps: int) -> None:
    with av.open(str(path), mode="w") as container:
        stream = container.add_stream("libx264", rate=fps)
        stream.width, stream.height, stream.pix_fmt = 320, 240, "yuv420p"
        stream.time_base = SOURCE_TIME_BASE
        stream.codec_context.time_base = SOURCE_TIME_BASE
        for index, time_s in enumerate(frame_times_s):
            pixels = np.full((240, 320, 3), index, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts = round(time_s / SOURCE_TIME_BASE)
            frame.time_base = SOURCE_TIME_BASE
            container.mux(stream.encode(frame))
        container.mux(stream.encode(None))


def _red_corner(pixels: np.ndarray) -> str:
    height, width = pixels.shape[:2]
    corners = {
        "top_left": pixels[: height // 4, : width // 4],
        "top_right": pixels[: height // 4, -width // 4 :],
        "bottom_left": pixels[-height // 4 :, : width // 4],
        "bottom_right": pixels[-height // 4 :, -width // 4 :],
    }
    return max(corners, key=lambda name: float(corners[name][..., 0].mean()))
