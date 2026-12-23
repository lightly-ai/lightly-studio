from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing
from io import BytesIO
from pathlib import Path

import av
import numpy as np
import pytest
from av.codec.context import ThreadType
from av.video.frame import VideoFrame
from pytest_mock import MockerFixture

from lightly_studio.core.video import video_reader
from lightly_studio.core.video.video_reader import VideoReader
from tests.resolvers.video.helpers import create_video_file


def test_decode__device_priority_and_midstream_fallback(mocker: MockerFixture) -> None:
    file = BytesIO(b"video")
    hwaccel = mocker.patch.object(av.codec, "hwaccel", create=True)
    hwaccel.hwdevices_available.return_value = ["videotoolbox", "cuda"]
    hwaccel.HWAccel.side_effect = [mocker.sentinel.cuda, mocker.sentinel.videotoolbox]
    hardware, software = mocker.MagicMock(), mocker.MagicMock()
    hardware.streams.video = [None, mocker.MagicMock()]
    software.streams.video = [None, mocker.MagicMock()]
    software.streams.video[1].codec_context.is_open = False
    frames = [VideoFrame(), VideoFrame(), VideoFrame()]

    def fail_after_first_frame() -> Iterator[VideoFrame]:
        yield frames[0]
        raise av.FFmpegError(1, "device lost")

    hardware.decode.return_value = fail_after_first_frame()
    software.decode.return_value = iter(frames)
    open_video = mocker.patch.object(
        av, "open", side_effect=[av.FFmpegError(1, "no driver"), hardware, software]
    )

    with closing(VideoReader(file=file, video_channel=1, num_decode_threads=3)) as reader:
        file.seek(4)
        assert list(reader.decode()) == frames
        assert file.tell() == 0
        assert reader.stream.codec_context.thread_type == ThreadType.AUTO
        assert reader.stream.codec_context.thread_count == 3

    assert [call.args[0] for call in hwaccel.HWAccel.call_args_list] == ["cuda", "videotoolbox"]
    assert open_video.call_args_list == [
        mocker.call(file, mode="r", hwaccel=mocker.sentinel.cuda),
        mocker.call(file, mode="r", hwaccel=mocker.sentinel.videotoolbox),
        mocker.call(file, mode="r"),
    ]
    hardware.decode.assert_called_once_with(hardware.streams.video[1])
    software.decode.assert_called_once_with(software.streams.video[1])
    hardware.close.assert_called_once()
    software.close.assert_called_once()


@pytest.mark.parametrize("use_hardware_decoder", [False, True])
def test_decode__without_hardware(
    mocker: MockerFixture, tmp_path: Path, use_hardware_decoder: bool
) -> None:
    path = tmp_path / "video.mp4"
    create_video_file(output_path=path, width=64, height=48, num_frames=3, fps=3)
    hwaccel = mocker.patch.object(av.codec, "hwaccel", create=True)
    hwaccel.hwdevices_available.return_value = []
    with (
        path.open("rb") as file,
        closing(VideoReader(file=file, use_hardware_decoder=use_hardware_decoder)) as reader,
    ):
        frames = list(reader.decode())
        assert len(frames) == 3
        assert video_reader.to_rgb_image(frame=frames[0]).size == (64, 48)
    assert hwaccel.hwdevices_available.call_count == int(use_hardware_decoder)
    hwaccel.HWAccel.assert_not_called()


def test_to_rgb_image__full_range_hardware_frame(mocker: MockerFixture) -> None:
    if not hasattr(pytest.importorskip("av.codec.hwaccel").HWAccel, "is_hw_owned"):
        pytest.skip("This PyAV build does not support hardware-owned frames")

    # After download NV12 loses its range metadata. Luma 16 is gray in a full-range video.
    nv12 = np.array([[16, 16], [16, 16], [128, 128]], dtype=np.uint8)
    downloaded = VideoFrame.from_ndarray(nv12, format="nv12")
    hardware = mocker.Mock()
    hardware.format.components = ()
    hardware.color_range = 2  # AVCOL_RANGE_JPEG (full range).
    hardware.reformat.side_effect = downloaded.reformat

    image = video_reader.to_rgb_image(frame=hardware)

    assert image.getpixel((0, 0)) == (16, 16, 16)
