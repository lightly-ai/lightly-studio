"""Builds small MCAP files to read in the tests.

The fixtures use ROS 2 message definitions because they can be written without any
compiled schemas.
"""

from __future__ import annotations

import io
import json
import struct
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

import av
import numpy as np
from av import VideoStream
from av.video.codeccontext import VideoCodecContext
from mcap.writer import Writer as RawWriter
from mcap_ros2.writer import Writer
from PIL import Image

CAMERA_VIDEO_TOPIC = "/cam/front/compressed_video"
CAMERA_INFO_TOPIC = "/cam/front/camera_info"
LIDAR_POINTS_TOPIC = "/lidar/points"
CAMERA_IMAGE_TOPIC = "/cam/front/compressed_image"
STATIC_TRANSFORM_TOPIC = "/tf_static"
DYNAMIC_TRANSFORM_TOPIC = "/tf"

CAMERA_FRAME_ID = "cam_front_optical"
LIDAR_FRAME_ID = "livox_front_left"
BASE_FRAME_ID = "base_link"
WORLD_FRAME_ID = "map"

# The log times of the video frames, one frame every 100 ms. The frames at index 0 and
# 2 are keyframes.
VIDEO_LOG_TIMES_NS = (1_000_000_000, 1_100_000_000, 1_200_000_000, 1_300_000_000)
VIDEO_KEYFRAME_LOG_TIMES_NS = (1_000_000_000, 1_200_000_000)

LIDAR_LOG_TIMES_NS = (1_050_000_000, 1_250_000_000)
CAMERA_INFO_LOG_TIME_NS = 1_000_000_000
STATIC_TRANSFORM_LOG_TIME_NS = 900_000_000

# The AV1 OBU types, and the header bit that says an OBU size follows the header.
AV1_OBU_SEQUENCE_HEADER = 1
AV1_OBU_TEMPORAL_DELIMITER = 2
AV1_OBU_FRAME_HEADER = 3
AV1_OBU_FRAME = 6
_AV1_OBU_HAS_SIZE_FIELD = 0b10

CAMERA_MATRIX = (600.0, 0.0, 320.0, 0.0, 600.0, 240.0, 0.0, 0.0, 1.0)
IMAGE_WIDTH = 640
IMAGE_HEIGHT = 480

# The log times of the compressed-image frames, one every 100 ms.
IMAGE_LOG_TIMES_NS = (1_000_000_000, 1_100_000_000, 1_200_000_000)
IMAGE_FORMAT = "jpeg"

_HEADER_MSGDEF = """
================================================================================
MSG: std_msgs/Header
builtin_interfaces/Time stamp
string frame_id
"""

_COMPRESSED_VIDEO_MSGDEF = """
builtin_interfaces/Time timestamp
string frame_id
uint8[] data
string format
"""

_CAMERA_INFO_MSGDEF = (
    """
std_msgs/Header header
uint32 height
uint32 width
string distortion_model
float64[] d
float64[9] k
float64[9] r
float64[12] p
uint32 binning_x
uint32 binning_y
sensor_msgs/RegionOfInterest roi
"""
    + _HEADER_MSGDEF
    + """
================================================================================
MSG: sensor_msgs/RegionOfInterest
uint32 x_offset
uint32 y_offset
uint32 height
uint32 width
bool do_rectify
"""
)

_ROS_COMPRESSED_IMAGE_MSGDEF = (
    """
std_msgs/Header header
string format
uint8[] data
"""
    + _HEADER_MSGDEF
)

_COMPRESSED_IMAGE_MSGDEF = """
builtin_interfaces/Time timestamp
string frame_id
uint8[] data
string format
"""

_POINT_CLOUD_MSGDEF = (
    """
std_msgs/Header header
uint32 height
uint32 width
sensor_msgs/PointField[] fields
bool is_bigendian
uint32 point_step
uint32 row_step
uint8[] data
bool is_dense
"""
    + _HEADER_MSGDEF
    + """
================================================================================
MSG: sensor_msgs/PointField
string name
uint32 offset
uint8 datatype
uint32 count
"""
)

_TF_MESSAGE_MSGDEF = (
    """
geometry_msgs/TransformStamped[] transforms
================================================================================
MSG: geometry_msgs/TransformStamped
std_msgs/Header header
string child_frame_id
geometry_msgs/Transform transform
================================================================================
MSG: geometry_msgs/Transform
geometry_msgs/Vector3 translation
geometry_msgs/Quaternion rotation
================================================================================
MSG: geometry_msgs/Vector3
float64 x
float64 y
float64 z
================================================================================
MSG: geometry_msgs/Quaternion
float64 x
float64 y
float64 z
float64 w
"""
    + _HEADER_MSGDEF
)


def write_mcap(  # noqa: PLR0913
    path: Path,
    lidar_stamp_offset_ns: int = 0,
    video_stamp_offset_ns: int = 0,
    base_link_poses: Sequence[tuple[int, tuple[float, float, float]]] = (),
    tf_stamp_offset_ns: int = 0,
    video_access_units: Sequence[bytes] | None = None,
    metadata_records: Sequence[tuple[str, dict[str, str]]] = (),
    static_transform_topic: str = STATIC_TRANSFORM_TOPIC,
    dynamic_transform_topic: str = DYNAMIC_TRANSFORM_TOPIC,
) -> Path:
    """Writes an indexed MCAP file with a camera, a lidar, and static transforms.

    Args:
        path: The path to write the file to.
        lidar_stamp_offset_ns: Added to each lidar log time to form `header.stamp`.
            Zero keeps the stamp equal to the log time.
        video_stamp_offset_ns: Added to each video log time to form `timestamp`.
            Zero keeps the stamp equal to the log time.
        base_link_poses: `(log_time_ns, translation)` pairs, in log-time order. Each
            pair is written on `/tf` as the position of the base frame in the world
            frame, without rotation. Empty writes no `/tf` topic.
        tf_stamp_offset_ns: Added to each `/tf` log time to form `header.stamp`.
            Zero keeps the stamp equal to the log time.
        video_access_units: One decodable H.264 access unit per `VIDEO_LOG_TIMES_NS`
            entry, e.g. from `h264_access_units`. `None` writes H.265 placeholders
            that cannot be decoded.
        metadata_records: `(name, data)` pairs to add as Metadata records, in order.
        static_transform_topic: The topic the static transforms are written on.
        dynamic_transform_topic: The topic `base_link_poses` are written on.

    Returns:
        The path of the written file.
    """
    writer = Writer(output=str(path))
    for name, data in metadata_records:
        writer.add_metadata(name=name, data=data)
    video_schema = writer.register_msgdef(
        datatype="foxglove_msgs/msg/CompressedVideo", msgdef_text=_COMPRESSED_VIDEO_MSGDEF
    )
    camera_info_schema = writer.register_msgdef(
        datatype="sensor_msgs/msg/CameraInfo", msgdef_text=_CAMERA_INFO_MSGDEF
    )
    point_cloud_schema = writer.register_msgdef(
        datatype="sensor_msgs/msg/PointCloud2", msgdef_text=_POINT_CLOUD_MSGDEF
    )
    tf_schema = writer.register_msgdef(
        datatype="tf2_msgs/msg/TFMessage", msgdef_text=_TF_MESSAGE_MSGDEF
    )

    writer.write_message(
        topic=static_transform_topic,
        schema=tf_schema,
        message=_static_transforms_message(),
        log_time=STATIC_TRANSFORM_LOG_TIME_NS,
    )
    for log_time_ns, translation in base_link_poses:
        writer.write_message(
            topic=dynamic_transform_topic,
            schema=tf_schema,
            message={
                "transforms": [
                    _transform_stamped(
                        child_frame_id=BASE_FRAME_ID,
                        translation=translation,
                        rotation=(0.0, 0.0, 0.0, 1.0),
                        parent_frame_id=WORLD_FRAME_ID,
                        stamp_ns=log_time_ns + tf_stamp_offset_ns,
                    )
                ]
            },
            log_time=log_time_ns,
        )
    writer.write_message(
        topic=CAMERA_INFO_TOPIC,
        schema=camera_info_schema,
        message=_camera_info_message(),
        log_time=CAMERA_INFO_LOG_TIME_NS,
    )
    for index, log_time_ns in enumerate(VIDEO_LOG_TIMES_NS):
        message = _compressed_video_message(
            log_time_ns=log_time_ns, stamp_ns=log_time_ns + video_stamp_offset_ns
        )
        if video_access_units is not None:
            message = {**message, "data": video_access_units[index], "format": "h264"}
        writer.write_message(
            topic=CAMERA_VIDEO_TOPIC,
            schema=video_schema,
            message=message,
            log_time=log_time_ns,
        )
    for log_time_ns in LIDAR_LOG_TIMES_NS:
        writer.write_message(
            topic=LIDAR_POINTS_TOPIC,
            schema=point_cloud_schema,
            message=_point_cloud_message(stamp_ns=log_time_ns + lidar_stamp_offset_ns),
            log_time=log_time_ns,
        )
    writer.finish()
    return path


def write_mcap_with_compressed_image(path: Path) -> Path:
    """Writes an MCAP with a compressed-image camera topic, for camera-frame tests.

    Args:
        path: The path to write the file to.

    Returns:
        The path of the written file.
    """
    writer = Writer(output=str(path))
    image_schema = writer.register_msgdef(
        datatype="foxglove_msgs/msg/CompressedImage", msgdef_text=_COMPRESSED_IMAGE_MSGDEF
    )
    for log_time_ns in IMAGE_LOG_TIMES_NS:
        writer.write_message(
            topic=CAMERA_IMAGE_TOPIC,
            schema=image_schema,
            message=_compressed_image_message(log_time_ns),
            log_time=log_time_ns,
        )
    writer.finish()
    return path


def write_mcap_with_video(path: Path, frames: Sequence[tuple[int, bytes]]) -> Path:
    """Writes an MCAP with an H.264 video topic, for decoding tests.

    Args:
        path: The path to write the file to.
        frames: `(log_time_ns, access_unit)` pairs, in log-time order, e.g. from
            `h264_access_units`.

    Returns:
        The path of the written file.
    """
    writer = Writer(output=str(path))
    video_schema = writer.register_msgdef(
        datatype="foxglove_msgs/msg/CompressedVideo", msgdef_text=_COMPRESSED_VIDEO_MSGDEF
    )
    for log_time_ns, access_unit in frames:
        writer.write_message(
            topic=CAMERA_VIDEO_TOPIC,
            schema=video_schema,
            message={
                "timestamp": _time(log_time_ns),
                "frame_id": CAMERA_FRAME_ID,
                "data": access_unit,
                "format": "h264",
            },
            log_time=log_time_ns,
        )
    writer.finish()
    return path


def write_mcap_with_images(path: Path, frames: Sequence[tuple[int, bytes]]) -> Path:
    """Writes an MCAP with a `sensor_msgs/msg/CompressedImage` camera topic.

    The topic is `CAMERA_IMAGE_TOPIC`. Each `header.stamp` equals the log time.

    Args:
        path: The path to write the file to.
        frames: `(log_time_ns, encoded_picture)` pairs, in log-time order, e.g. from
            `encoded_image`.

    Returns:
        The path of the written file.
    """
    writer = Writer(output=str(path))
    image_schema = writer.register_msgdef(
        datatype="sensor_msgs/msg/CompressedImage", msgdef_text=_ROS_COMPRESSED_IMAGE_MSGDEF
    )
    for log_time_ns, picture in frames:
        writer.write_message(
            topic=CAMERA_IMAGE_TOPIC,
            schema=image_schema,
            message={
                "header": {"stamp": _time(log_time_ns), "frame_id": CAMERA_FRAME_ID},
                "format": "rgb8; jpeg compressed bgr8",
                "data": picture,
            },
            log_time=log_time_ns,
        )
    writer.finish()
    return path


def write_unchunked_mcap(path: Path) -> Path:
    """Writes an MCAP file with a summary but no chunk index.

    Args:
        path: The path to write the file to.

    Returns:
        The path of the written file.
    """
    writer = RawWriter(output=str(path), use_chunking=False)
    writer.start()
    schema_id = writer.register_schema(name="empty", encoding="", data=b"")
    channel_id = writer.register_channel(
        topic=LIDAR_POINTS_TOPIC, message_encoding="", schema_id=schema_id
    )
    writer.add_message(
        channel_id=channel_id, log_time=LIDAR_LOG_TIMES_NS[0], data=b"", publish_time=0
    )
    writer.finish()
    return path


def write_mcap_with_undecodable_compressed_image(path: Path) -> Path:
    """Writes an MCAP whose compressed-image topic has no decoder.

    The schema name marks the topic as an image, but its encoding is unknown, so no
    decoder factory can read the payloads.

    Args:
        path: The path to write the file to.

    Returns:
        The path of the written file.
    """
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(
            name="foxglove_msgs/msg/CompressedImage", encoding="unknown", data=b""
        )
        channel_id = writer.register_channel(
            topic=CAMERA_IMAGE_TOPIC, message_encoding="unknown", schema_id=schema_id
        )
        for log_time_ns in IMAGE_LOG_TIMES_NS:
            writer.add_message(
                channel_id=channel_id,
                log_time=log_time_ns,
                publish_time=log_time_ns,
                data=compressed_image_payload(log_time_ns),
            )
        writer.finish()
    return path


def write_mcap_with_undecodable_video(path: Path) -> Path:
    """Writes an MCAP whose video topic has no decoder.

    The schema name marks the topic as video, but its encoding is unknown, so no
    decoder factory can read the payloads and no keyframe can be detected.

    Args:
        path: The path to write the file to.

    Returns:
        The path of the written file.
    """
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(
            name="foxglove_msgs/msg/CompressedVideo", encoding="unknown", data=b""
        )
        channel_id = writer.register_channel(
            topic=CAMERA_VIDEO_TOPIC, message_encoding="unknown", schema_id=schema_id
        )
        for log_time_ns in VIDEO_LOG_TIMES_NS:
            writer.add_message(
                channel_id=channel_id,
                log_time=log_time_ns,
                publish_time=log_time_ns,
                data=h265_keyframe(),
            )
        writer.finish()
    return path


def write_mcap_with_undecodable_camera_info(path: Path) -> Path:
    """Writes an MCAP whose camera info topic has no decoder.

    The topic's encoding is unknown, so no decoder factory can read its payloads.

    Args:
        path: The path to write the file to.

    Returns:
        The path of the written file.
    """
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(
            name="sensor_msgs/msg/CameraInfo", encoding="unknown", data=b""
        )
        channel_id = writer.register_channel(
            topic=CAMERA_INFO_TOPIC, message_encoding="unknown", schema_id=schema_id
        )
        writer.add_message(
            channel_id=channel_id,
            log_time=CAMERA_INFO_LOG_TIME_NS,
            publish_time=CAMERA_INFO_LOG_TIME_NS,
            data=b"",
        )
        writer.finish()
    return path


def write_mcap_with_metadata(path: Path, records: Sequence[tuple[str, dict[str, str]]]) -> Path:
    """Writes an MCAP file with only Metadata records and no messages.

    Args:
        path: The path to write the file to.
        records: `(name, data)` pairs to add as Metadata records, in order.

    Returns:
        The path of the written file.
    """
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        for name, data in records:
            writer.add_metadata(name=name, data=data)
        writer.finish()
    return path


def write_mcap_with_malformed_json_video(path: Path, payload: bytes = b"not valid json") -> Path:
    """Writes an MCAP whose video topic is JSON-encoded with malformed payloads.

    The schema name marks the topic as video, and its encoding has a decoder, but
    the payloads are not valid video messages.

    Args:
        path: The path to write the file to.
        payload: The payload of each video message. The default is not valid JSON.

    Returns:
        The path of the written file.
    """
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(
            name="foxglove_msgs/msg/CompressedVideo", encoding="jsonschema", data=b""
        )
        channel_id = writer.register_channel(
            topic=CAMERA_VIDEO_TOPIC, message_encoding="json", schema_id=schema_id
        )
        for log_time_ns in VIDEO_LOG_TIMES_NS:
            writer.add_message(
                channel_id=channel_id,
                log_time=log_time_ns,
                publish_time=log_time_ns,
                data=payload,
            )
        writer.finish()
    return path


def write_json_mcap(
    path: Path,
    topic: str,
    schema_name: str,
    messages: Sequence[tuple[int, dict[str, Any]]],
) -> Path:
    """Writes an indexed MCAP whose messages are JSON-encoded dicts.

    Args:
        path: The path to write the file to.
        topic: The topic the messages are published on.
        schema_name: The schema name recorded on the channel.
        messages: `(log_time_ns, payload)` pairs, in log-time order.

    Returns:
        The path of the written file.
    """
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(name=schema_name, encoding="jsonschema", data=b"{}")
        channel_id = writer.register_channel(
            topic=topic, message_encoding="json", schema_id=schema_id
        )
        for log_time_ns, payload in messages:
            writer.add_message(
                channel_id=channel_id,
                log_time=log_time_ns,
                publish_time=log_time_ns,
                data=json.dumps(payload).encode(),
            )
        writer.finish()
    return path


def write_json_mcap_with_two_channels(
    path: Path,
    topic: str,
    log_times_ns: Sequence[int],
) -> Path:
    """Writes an indexed MCAP with one topic recorded on two JSON-encoded channels.

    Each channel has one message per log time. The payload of a message is
    `{"channel": index}`, with index 0 for the first channel and 1 for the second.

    Args:
        path: The path to write the file to.
        topic: The topic both channels publish on.
        log_times_ns: The log times of the messages of each channel.

    Returns:
        The path of the written file.
    """
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(
            name="test_msgs/msg/Json", encoding="jsonschema", data=b"{}"
        )
        channel_ids = [
            writer.register_channel(topic=topic, message_encoding="json", schema_id=schema_id)
            for _ in range(2)
        ]
        for log_time_ns in log_times_ns:
            for index, channel_id in enumerate(channel_ids):
                writer.add_message(
                    channel_id=channel_id,
                    log_time=log_time_ns,
                    publish_time=log_time_ns,
                    data=json.dumps({"channel": index}).encode(),
                )
        writer.finish()
    return path


def compressed_image_payload(log_time_ns: int) -> bytes:
    """Returns a distinguishable fake encoded-image payload for a given log time."""
    return f"{IMAGE_FORMAT}-bytes-{log_time_ns}".encode()


def h265_keyframe(payload: bytes = b"\x00\x01\x02") -> bytes:
    """Returns an Annex B H.265 frame holding an IDR picture."""
    return b"\x00\x00\x00\x01\x26\x01" + payload


def h265_delta_frame(payload: bytes = b"\x00\x01\x02") -> bytes:
    """Returns an Annex B H.265 frame holding a trailing picture."""
    return b"\x00\x00\x00\x01\x02\x01" + payload


def h264_keyframe(payload: bytes = b"\x00\x01\x02") -> bytes:
    """Returns an Annex B H.264 frame holding an IDR picture."""
    return b"\x00\x00\x00\x01\x65" + payload


def h264_delta_frame(payload: bytes = b"\x00\x01\x02") -> bytes:
    """Returns an Annex B H.264 frame holding a non-IDR picture."""
    return b"\x00\x00\x00\x01\x41" + payload


def av1_keyframe(sequence_header: bytes = b"\x00\x00\x00") -> bytes:
    """Returns an AV1 temporal unit with a sequence header and a shown key frame.

    Args:
        sequence_header: The payload of the sequence header OBU. Its first byte holds
            the `reduced_still_picture_header` flag in bit 3.
    """
    return av1_temporal_unit(
        obus=[(AV1_OBU_SEQUENCE_HEADER, sequence_header), (AV1_OBU_FRAME, b"\x10\x00")]
    )


def av1_delta_frame() -> bytes:
    """Returns an AV1 temporal unit with a sequence header and a shown inter frame."""
    return av1_temporal_unit(
        obus=[(AV1_OBU_SEQUENCE_HEADER, b"\x00\x00\x00"), (AV1_OBU_FRAME, b"\x30\x00")]
    )


def av1_temporal_unit(obus: Sequence[tuple[int, bytes]]) -> bytes:
    """Returns a temporal delimiter and the OBUs in the low overhead bitstream format.

    Args:
        obus: The type and the payload of each OBU after the temporal delimiter. A
            payload must be shorter than 128 bytes.
    """
    temporal_unit = bytes([AV1_OBU_TEMPORAL_DELIMITER << 3 | _AV1_OBU_HAS_SIZE_FIELD, 0])
    for obu_type, payload in obus:
        header = obu_type << 3 | _AV1_OBU_HAS_SIZE_FIELD
        temporal_unit += bytes([header, len(payload)]) + payload
    return temporal_unit


def av1_access_units(gray_levels: Sequence[int], width: int = 64, height: int = 64) -> list[bytes]:
    """Encodes one solid gray frame per gray level as real, decodable AV1.

    The first frame is a keyframe and the others are inter frames. The stream uses low
    delay prediction, so the decoder outputs each frame as soon as it gets its temporal
    unit. SVT-AV1 needs a frame size of at least 64x64 pixels.

    Args:
        gray_levels: The gray level (0-255) of each frame.
        width: The frame width in pixels.
        height: The frame height in pixels.

    Returns:
        One temporal unit per frame, in decoding order.
    """
    encoder = av.CodecContext.create("libsvtav1", "w")
    assert isinstance(encoder, VideoCodecContext)
    encoder.width = width
    encoder.height = height
    encoder.pix_fmt = "yuv420p"
    encoder.time_base = Fraction(1, 25)
    encoder.options = {"preset": "12", "svtav1-params": "lookahead=0:pred-struct=1"}
    access_units: list[bytes] = []
    for pts, gray_level in enumerate(gray_levels):
        pixels = np.full((height, width, 3), gray_level, dtype=np.uint8)
        frame = av.VideoFrame.from_ndarray(pixels, format="rgb24").reformat(format="yuv420p")
        frame.pts = pts
        access_units.extend(bytes(packet) for packet in encoder.encode(frame))
    access_units.extend(bytes(packet) for packet in encoder.encode(None))
    return access_units


def h264_access_units(gray_levels: Sequence[int], width: int = 16, height: int = 16) -> list[bytes]:
    """Encodes one solid gray frame per gray level as real, decodable H.264.

    The first frame is a keyframe and the others are delta frames. The stream has no
    B-frames, so the decoder outputs each frame as soon as it gets its access unit.

    Args:
        gray_levels: The gray level (0-255) of each frame.
        width: The frame width in pixels.
        height: The frame height in pixels.

    Returns:
        One Annex B access unit per frame, in decoding order.
    """
    buf = io.BytesIO()
    access_units: list[bytes] = []
    with av.open(buf, "w", format="h264") as container:
        stream = container.add_stream("libx264", rate=25)
        assert isinstance(stream, VideoStream)
        stream.width = width
        stream.height = height
        stream.pix_fmt = "yuv420p"
        stream.options = {"tune": "zerolatency", "preset": "ultrafast"}
        for pts, gray_level in enumerate(gray_levels):
            pixels = np.full((height, width, 3), gray_level, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24").reformat(format="yuv420p")
            frame.pts = pts
            access_units.extend(bytes(packet) for packet in stream.encode(frame))
        access_units.extend(bytes(packet) for packet in stream.encode())
    return access_units


def encoded_image(
    gray_level: int, width: int = 16, height: int = 16, image_format: str = "JPEG"
) -> bytes:
    """Encodes one solid gray RGB picture as an image file, e.g. a JPEG or a PNG.

    Args:
        gray_level: The gray level (0-255) of every pixel.
        width: The picture width in pixels.
        height: The picture height in pixels.
        image_format: The Pillow format name of the file, e.g. `"JPEG"` or `"PNG"`.

    Returns:
        The encoded file.
    """
    output = io.BytesIO()
    Image.new(mode="RGB", size=(width, height), color=(gray_level,) * 3).save(
        output, format=image_format
    )
    return output.getvalue()


def jpeg_mean_gray_level(data: bytes) -> float:
    """Returns the mean gray level (0-255) of a JPEG image."""
    image = Image.open(io.BytesIO(data)).convert("L")
    return float(np.asarray(image).mean())


def _compressed_image_message(log_time_ns: int) -> dict[str, Any]:
    return {
        "timestamp": _time(log_time_ns),
        "frame_id": CAMERA_FRAME_ID,
        "data": compressed_image_payload(log_time_ns),
        "format": IMAGE_FORMAT,
    }


def _compressed_video_message(log_time_ns: int, stamp_ns: int | None = None) -> dict[str, Any]:
    is_keyframe = log_time_ns in VIDEO_KEYFRAME_LOG_TIMES_NS
    timestamp_ns = log_time_ns if stamp_ns is None else stamp_ns
    return {
        "timestamp": _time(timestamp_ns),
        "frame_id": CAMERA_FRAME_ID,
        "data": h265_keyframe() if is_keyframe else h265_delta_frame(),
        "format": "h265",
    }


def _camera_info_message() -> dict[str, Any]:
    return {
        "header": {"stamp": _time(CAMERA_INFO_LOG_TIME_NS), "frame_id": CAMERA_FRAME_ID},
        "height": IMAGE_HEIGHT,
        "width": IMAGE_WIDTH,
        "distortion_model": "plumb_bob",
        "d": [0.1, 0.01, 0.0, 0.0, 0.0],
        "k": list(CAMERA_MATRIX),
        "r": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
        "p": [600.0, 0.0, 320.0, 0.0, 0.0, 600.0, 240.0, 0.0, 0.0, 0.0, 1.0, 0.0],
        "binning_x": 0,
        "binning_y": 0,
        "roi": {
            "x_offset": 0,
            "y_offset": 0,
            "height": 0,
            "width": 0,
            "do_rectify": False,
        },
    }


def _point_cloud_message(stamp_ns: int) -> dict[str, Any]:
    return {
        "header": {"stamp": _time(stamp_ns), "frame_id": LIDAR_FRAME_ID},
        "height": 1,
        "width": 1,
        "fields": [
            {"name": name, "offset": index * 4, "datatype": 7, "count": 1}
            for index, name in enumerate(("x", "y", "z"))
        ],
        "is_bigendian": False,
        "point_step": 12,
        "row_step": 12,
        "data": struct.pack("<fff", 1.0, 2.0, 3.0),
        "is_dense": True,
    }


def _static_transforms_message() -> dict[str, Any]:
    """Returns a TF message with the camera and the lidar mounted on the base frame.

    The camera is rotated by 90 degrees around the z axis, so that composing the two
    edges gives a transform that is not a pure translation.
    """
    return {
        "transforms": [
            _transform_stamped(
                child_frame_id=CAMERA_FRAME_ID,
                translation=(1.0, 0.0, 2.0),
                rotation=(0.0, 0.0, 0.7071067811865476, 0.7071067811865476),
            ),
            _transform_stamped(
                child_frame_id=LIDAR_FRAME_ID,
                translation=(0.0, 1.0, 2.0),
                rotation=(0.0, 0.0, 0.0, 1.0),
            ),
        ]
    }


def _transform_stamped(
    child_frame_id: str,
    translation: tuple[float, float, float],
    rotation: tuple[float, float, float, float],
    parent_frame_id: str = BASE_FRAME_ID,
    stamp_ns: int = STATIC_TRANSFORM_LOG_TIME_NS,
) -> dict[str, Any]:
    x, y, z = translation
    quaternion_x, quaternion_y, quaternion_z, quaternion_w = rotation
    return {
        "header": {
            "stamp": _time(stamp_ns),
            "frame_id": parent_frame_id,
        },
        "child_frame_id": child_frame_id,
        "transform": {
            "translation": {"x": x, "y": y, "z": z},
            "rotation": {
                "x": quaternion_x,
                "y": quaternion_y,
                "z": quaternion_z,
                "w": quaternion_w,
            },
        },
    }


def _time(log_time_ns: int) -> dict[str, int]:
    return {"sec": log_time_ns // 1_000_000_000, "nanosec": log_time_ns % 1_000_000_000}
