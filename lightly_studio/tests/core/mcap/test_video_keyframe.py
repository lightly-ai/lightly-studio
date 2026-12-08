from __future__ import annotations

from types import SimpleNamespace

import pytest

from lightly_studio.core.mcap import video_keyframe
from tests.core.mcap import helpers


def test_is_keyframe_message() -> None:
    message = SimpleNamespace(data=helpers.h265_keyframe(), format="h265")
    assert video_keyframe.is_keyframe_message(message)


def test_is_keyframe_message__delta_frame() -> None:
    message = SimpleNamespace(data=helpers.h265_delta_frame(), format="h265")
    assert not video_keyframe.is_keyframe_message(message)


def test_is_keyframe_message__dict() -> None:
    message = {"data": helpers.h264_keyframe(), "format": "h264"}
    assert video_keyframe.is_keyframe_message(message)


def test_is_keyframe_message__unsupported_format() -> None:
    message = SimpleNamespace(data=helpers.h265_keyframe(), format="vp9")
    assert not video_keyframe.is_keyframe_message(message)


def test_is_keyframe_message__no_payload() -> None:
    message = SimpleNamespace(format="h265")
    assert not video_keyframe.is_keyframe_message(message)


@pytest.mark.parametrize(
    ("video_format", "expected"),
    [("h265", True), ("HEVC", True), ("h264", True), ("vp9", False), ("av1", True), ("AV01", True)],
)
def test_is_format_supported(video_format: str, expected: bool) -> None:
    assert video_keyframe.is_format_supported(video_format) == expected


def test_is_keyframe__h265() -> None:
    assert video_keyframe.is_keyframe(data=helpers.h265_keyframe(), video_format="h265")
    assert not video_keyframe.is_keyframe(data=helpers.h265_delta_frame(), video_format="h265")


def test_is_keyframe__h265_after_parameter_sets() -> None:
    # A keyframe is commonly preceded by the VPS, SPS, and PPS NAL units.
    video_parameter_set = b"\x00\x00\x00\x01\x40\x01\x0c"
    sequence_parameter_set = b"\x00\x00\x00\x01\x42\x01\x01"
    data = video_parameter_set + sequence_parameter_set + helpers.h265_keyframe()
    assert video_keyframe.is_keyframe(data=data, video_format="h265")


def test_is_keyframe__h265_three_byte_start_code() -> None:
    data = b"\x00\x00\x01\x26\x01\x00\x01"
    assert video_keyframe.is_keyframe(data=data, video_format="h265")


def test_is_keyframe__h264() -> None:
    assert video_keyframe.is_keyframe(data=helpers.h264_keyframe(), video_format="h264")
    assert not video_keyframe.is_keyframe(data=helpers.h264_delta_frame(), video_format="h264")


def test_is_keyframe__av1() -> None:
    assert video_keyframe.is_keyframe(data=helpers.av1_keyframe(), video_format="av1")
    assert not video_keyframe.is_keyframe(data=helpers.av1_delta_frame(), video_format="av1")


def test_is_keyframe__av1_encoded() -> None:
    keyframe, delta_frame = helpers.av1_access_units(gray_levels=[0, 255])
    assert video_keyframe.is_keyframe(data=keyframe, video_format="av1")
    assert not video_keyframe.is_keyframe(data=delta_frame, video_format="av1")


def test_is_keyframe__av1_frame_header_obu() -> None:
    data = helpers.av1_temporal_unit(
        obus=[
            (helpers.AV1_OBU_SEQUENCE_HEADER, b"\x00\x00\x00"),
            (helpers.AV1_OBU_FRAME_HEADER, b"\x10\x00"),
        ]
    )
    assert video_keyframe.is_keyframe(data=data, video_format="av1")


def test_is_keyframe__av1_no_sequence_header() -> None:
    data = helpers.av1_temporal_unit(obus=[(helpers.AV1_OBU_FRAME, b"\x10\x00")])
    assert not video_keyframe.is_keyframe(data=data, video_format="av1")


@pytest.mark.parametrize(
    "frame_header",
    [
        b"\x00\x00",  # A hidden key frame.
        b"\x80\x00",  # A frame that shows an earlier frame again.
    ],
)
def test_is_keyframe__av1_not_shown_key_frame(frame_header: bytes) -> None:
    data = helpers.av1_temporal_unit(
        obus=[
            (helpers.AV1_OBU_SEQUENCE_HEADER, b"\x00\x00\x00"),
            (helpers.AV1_OBU_FRAME, frame_header),
        ]
    )
    assert not video_keyframe.is_keyframe(data=data, video_format="av1")


def test_is_keyframe__av1_reduced_still_picture_header() -> None:
    # Every frame of a still picture stream is a key frame, so its header has no frame type.
    data = helpers.av1_temporal_unit(
        obus=[
            (helpers.AV1_OBU_SEQUENCE_HEADER, b"\x08\x00\x00"),
            (helpers.AV1_OBU_FRAME, b"\xff\x00"),
        ]
    )
    assert video_keyframe.is_keyframe(data=data, video_format="av1")


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x12",  # A header without its size.
        b"\x0a\x05\x00",  # A sequence header shorter than its size.
        b"\x0a\x80",  # A size whose last byte is missing.
    ],
)
def test_is_keyframe__av1_truncated(data: bytes) -> None:
    assert not video_keyframe.is_keyframe(data=data, video_format="av1")


def test_is_keyframe__no_start_code() -> None:
    assert not video_keyframe.is_keyframe(data=b"\x26\x01\x00\x01", video_format="h265")


def test_is_keyframe__empty_payload() -> None:
    assert not video_keyframe.is_keyframe(data=b"", video_format="h265")


def test_is_keyframe__truncated_after_start_code() -> None:
    assert not video_keyframe.is_keyframe(data=b"\x00\x00\x00\x01", video_format="h265")


def test_is_keyframe__unsupported_format() -> None:
    with pytest.raises(ValueError, match=r"Cannot detect keyframes in video format 'vp9'\."):
        video_keyframe.is_keyframe(data=helpers.h265_keyframe(), video_format="vp9")
