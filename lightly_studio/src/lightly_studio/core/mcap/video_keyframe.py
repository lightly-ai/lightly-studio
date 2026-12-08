"""Keyframe detection in compressed video payloads.

A video frame can only be decoded starting from the keyframe it depends on, so a
frame locator carries the log time of that keyframe. Finding keyframes needs the
compressed bitstream, which is why the payload is read here and nowhere else. The
payload never leaves this module.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from lightly_studio.core.mcap import _video_formats, message_fields

# NAL unit start code of an Annex B byte stream. Also matches the four byte variant
# `00 00 00 01`, whose last three bytes are the same.
_START_CODE = b"\x00\x00\x01"

# An H.264 instantaneous decoder refresh picture.
_H264_NAL_TYPE_IDR = 5

# The H.265 intra random access point pictures, from BLA_W_LP to RSV_IRAP_VCL23.
_H265_NAL_TYPE_IRAP_FIRST = 16
_H265_NAL_TYPE_IRAP_LAST = 23

# The AV1 OBU types that the keyframe check reads.
_AV1_OBU_SEQUENCE_HEADER = 1
_AV1_OBU_FRAME_HEADER = 3
_AV1_OBU_FRAME = 6

# The bits of the AV1 OBU header byte.
_AV1_OBU_TYPE_SHIFT = 3
_AV1_OBU_TYPE_MASK = 0x0F
_AV1_OBU_EXTENSION_FLAG = 0x04
_AV1_OBU_HAS_SIZE_FIELD = 0x02

# A LEB128 byte holds 7 bits of the value. The continuation bit says a byte follows.
# The AV1 spec allows at most 8 bytes.
_LEB128_VALUE_MASK = 0x7F
_LEB128_CONTINUATION = 0x80
_LEB128_VALUE_BITS = 7
_LEB128_MAX_BYTES = 8

# The first byte of a sequence header starts with `seq_profile` (3 bits),
# `still_picture`, and `reduced_still_picture_header`.
_AV1_REDUCED_STILL_PICTURE_HEADER = 0x08

# The first byte of a frame header starts with `show_existing_frame`, `frame_type`
# (2 bits), and `show_frame`.
_AV1_SHOW_EXISTING_FRAME = 0x80
_AV1_FRAME_TYPE_SHIFT = 5
_AV1_FRAME_TYPE_MASK = 0x03
_AV1_FRAME_TYPE_KEY = 0
_AV1_SHOW_FRAME = 0x10


def is_keyframe_message(decoded_message: Any) -> bool:
    """Returns whether a decoded video message holds a keyframe.

    Args:
        decoded_message: A decoded compressed video message.

    Returns:
        Whether the message holds a keyframe. `False` if the payload or its format
        cannot be read, for example because the format is not supported.
    """
    data = message_fields.get_field(decoded_message, _video_formats.DATA_FIELDS)
    video_format = message_fields.get_field(decoded_message, _video_formats.FORMAT_FIELDS)
    if not isinstance(data, bytes) or not isinstance(video_format, str):
        return False
    if not is_format_supported(video_format):
        return False
    return is_keyframe(data=data, video_format=video_format)


def is_format_supported(video_format: str) -> bool:
    """Returns whether keyframes can be detected in a video format.

    Args:
        video_format: The video format as recorded in the message, e.g. `h265`.

    Returns:
        Whether `is_keyframe` accepts the format.
    """
    normalized = _video_formats.normalize_format(video_format)
    return (
        normalized in _video_formats.H264_FORMATS
        or normalized in _video_formats.H265_FORMATS
        or normalized in _video_formats.AV1_FORMATS
    )


def is_keyframe(data: bytes, video_format: str) -> bool:
    """Returns whether a compressed video payload holds a keyframe.

    An H.264 or H.265 payload is expected in Annex B format, and an AV1 payload in the
    low overhead bitstream format. MCAP recordings of compressed video use these
    formats.

    Args:
        data: The compressed payload of a single video frame.
        video_format: The video format of the payload, e.g. `h265`.

    Returns:
        Whether the payload holds a keyframe, meaning a frame that can be decoded
        without any preceding frame.

    Raises:
        ValueError: If keyframes cannot be detected in the format.
    """
    normalized = _video_formats.normalize_format(video_format)
    if normalized in _video_formats.H264_FORMATS:
        return any(
            nal_header & 0x1F == _H264_NAL_TYPE_IDR for nal_header in _iter_nal_headers(data)
        )
    if normalized in _video_formats.H265_FORMATS:
        return any(
            _H265_NAL_TYPE_IRAP_FIRST <= (nal_header >> 1) & 0x3F <= _H265_NAL_TYPE_IRAP_LAST
            for nal_header in _iter_nal_headers(data)
        )
    if normalized in _video_formats.AV1_FORMATS:
        return _is_av1_keyframe(data=data)
    raise ValueError(f"Cannot detect keyframes in video format '{video_format}'.")


def _is_av1_keyframe(data: bytes) -> bool:
    """Returns whether an AV1 temporal unit starts a sequence with a shown key frame.

    The sequence header is necessary because a decoder that starts at this message
    has not seen an earlier one.
    """
    obus = list(_iter_av1_obus(data))
    sequence_header = next(
        (payload for obu_type, payload in obus if obu_type == _AV1_OBU_SEQUENCE_HEADER), None
    )
    if not sequence_header:
        return False
    if sequence_header[0] & _AV1_REDUCED_STILL_PICTURE_HEADER:
        return True
    return any(
        _is_shown_av1_key_frame(frame_header=payload)
        for obu_type, payload in obus
        if obu_type in (_AV1_OBU_FRAME_HEADER, _AV1_OBU_FRAME)
    )


def _is_shown_av1_key_frame(frame_header: bytes) -> bool:
    """Returns whether a frame header is a shown key frame.

    The stream must not use the reduced still picture header, which has no frame type.
    """
    if not frame_header:
        return False
    first_byte = frame_header[0]
    frame_type = (first_byte >> _AV1_FRAME_TYPE_SHIFT) & _AV1_FRAME_TYPE_MASK
    return (
        not first_byte & _AV1_SHOW_EXISTING_FRAME
        and frame_type == _AV1_FRAME_TYPE_KEY
        and bool(first_byte & _AV1_SHOW_FRAME)
    )


def _iter_av1_obus(data: bytes) -> Iterator[tuple[int, bytes]]:
    """Yields the type and the payload of every OBU in the low overhead bitstream format.

    Iteration stops at the first OBU that is truncated.
    """
    offset = 0
    while offset < len(data):
        header = data[offset]
        obu_type = (header >> _AV1_OBU_TYPE_SHIFT) & _AV1_OBU_TYPE_MASK
        offset += 2 if header & _AV1_OBU_EXTENSION_FLAG else 1
        if not header & _AV1_OBU_HAS_SIZE_FIELD:
            yield obu_type, data[offset:]
            return
        size_and_offset = _read_leb128(data=data, offset=offset)
        if size_and_offset is None:
            return
        size, offset = size_and_offset
        if offset + size > len(data):
            return
        yield obu_type, data[offset : offset + size]
        offset += size


def _read_leb128(data: bytes, offset: int) -> tuple[int, int] | None:
    """Returns a LEB128 value and the offset after it, or `None` if it is truncated."""
    value = 0
    for index in range(_LEB128_MAX_BYTES):
        if offset + index >= len(data):
            return None
        byte = data[offset + index]
        value |= (byte & _LEB128_VALUE_MASK) << (_LEB128_VALUE_BITS * index)
        if not byte & _LEB128_CONTINUATION:
            return value, offset + index + 1
    return None


def _iter_nal_headers(data: bytes) -> Iterator[int]:
    """Yields the first header byte of every NAL unit in an Annex B byte stream.

    Args:
        data: An Annex B byte stream.

    Yields:
        The byte that follows each start code. It holds the NAL unit type in both
        H.264 and H.265.
    """
    offset = 0
    while True:
        start_code_at = data.find(_START_CODE, offset)
        if start_code_at == -1:
            return
        header_at = start_code_at + len(_START_CODE)
        if header_at >= len(data):
            return
        yield data[header_at]
        offset = header_at
