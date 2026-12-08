from __future__ import annotations

from pathlib import Path

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from mcap.records import Schema
from mcap.well_known import MessageEncoding, SchemaEncoding
from mcap.writer import Writer as RawWriter
from mcap_ros2._dynamic import serialize_dynamic

from lightly_studio.core.mcap import decoding
from lightly_studio.core.mcap.reader import McapFileReader


def test_rewrite_ros1_time_types() -> None:
    schema_text = "time timestamp\nduration lifetime\nstring frame_id\n"

    assert decoding._rewrite_ros1_time_types(schema_text=schema_text) == (
        "builtin_interfaces/Time timestamp\nbuiltin_interfaces/Duration lifetime\nstring frame_id\n"
    )


def test_rewrite_ros1_time_types__arrays_and_indentation() -> None:
    schema_text = "time[] stamps\n  duration lifetime\n"

    assert decoding._rewrite_ros1_time_types(schema_text=schema_text) == (
        "builtin_interfaces/Time[] stamps\n  builtin_interfaces/Duration lifetime\n"
    )


def test_rewrite_ros1_time_types__unchanged() -> None:
    schema_text = "builtin_interfaces/Time timestamp\nstring timezone\n"

    assert decoding._rewrite_ros1_time_types(schema_text=schema_text) == schema_text


def test_ros2_decoder_factory__time_fields() -> None:
    schema_text = "time timestamp\nduration lifetime\nstring frame_id\n"
    payload = _encode_cdr(
        schema_text=schema_text,
        message={
            "timestamp": {"sec": 1, "nanosec": 500_000_000},
            "lifetime": {"sec": 0, "nanosec": 150_000_000},
            "frame_id": "odom",
        },
    )

    decoder = decoding.Ros2DecoderFactory().decoder_for(
        message_encoding=MessageEncoding.CDR,
        schema=Schema(
            id=1,
            name="test_msgs/msg/Stamp",
            encoding=SchemaEncoding.ROS2,
            data=schema_text.encode(),
        ),
    )

    assert decoder is not None
    decoded = decoder(payload)
    assert decoded.timestamp.sec == 1
    assert decoded.timestamp.nanosec == 500_000_000
    assert decoded.lifetime.sec == 0
    assert decoded.lifetime.nanosec == 150_000_000
    assert decoded.frame_id == "odom"


def test_get_decoded_message_at__ros1_time_fields(tmp_path: Path) -> None:
    schema_text = "time timestamp\nstring frame_id\n"
    payload = _encode_cdr(
        schema_text=schema_text,
        message={"timestamp": {"sec": 2, "nanosec": 250_000_000}, "frame_id": "base_link"},
    )
    path = tmp_path / "stamp.mcap"
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(
            name="test_msgs/msg/Stamp",
            encoding=SchemaEncoding.ROS2,
            data=schema_text.encode(),
        )
        channel_id = writer.register_channel(
            topic="/stamp", message_encoding=MessageEncoding.CDR, schema_id=schema_id
        )
        writer.add_message(channel_id=channel_id, log_time=1000, publish_time=1000, data=payload)
        writer.finish()

    with McapFileReader(path) as reader:
        message = reader.get_decoded_message_at(channel_id=channel_id, timestamp_ns=1000)

    assert message is not None
    assert message.log_time_ns == 1000
    assert message.decoded_message.timestamp.sec == 2
    assert message.decoded_message.timestamp.nanosec == 250_000_000
    assert message.decoded_message.frame_id == "base_link"


def test_get_decoded_message_at__protobuf(tmp_path: Path) -> None:
    file_descriptor = _stamp_file_descriptor()
    stamp_class = _message_class(file_descriptor=file_descriptor, name="test_msgs.Stamp")
    payload = stamp_class(frame_id="left_camera", width=1280).SerializeToString()
    path = tmp_path / "stamp.mcap"
    with path.open("wb") as stream:
        writer = RawWriter(output=stream)
        writer.start()
        schema_id = writer.register_schema(
            name="test_msgs.Stamp",
            encoding=SchemaEncoding.Protobuf,
            data=descriptor_pb2.FileDescriptorSet(file=[file_descriptor]).SerializeToString(),
        )
        channel_id = writer.register_channel(
            topic="/stamp", message_encoding=MessageEncoding.Protobuf, schema_id=schema_id
        )
        writer.add_message(channel_id=channel_id, log_time=1000, publish_time=1000, data=payload)
        writer.finish()

    with McapFileReader(path) as reader:
        message = reader.get_decoded_message_at(channel_id=channel_id, timestamp_ns=1000)

    assert message is not None
    assert message.decoded_message.frame_id == "left_camera"
    assert message.decoded_message.width == 1280


def _stamp_file_descriptor() -> descriptor_pb2.FileDescriptorProto:
    """Returns a proto file with a `test_msgs.Stamp` message of a string and an int field."""
    return descriptor_pb2.FileDescriptorProto(
        name="test_msgs/stamp.proto",
        package="test_msgs",
        syntax="proto3",
        message_type=[
            descriptor_pb2.DescriptorProto(
                name="Stamp",
                field=[
                    descriptor_pb2.FieldDescriptorProto(
                        name="frame_id",
                        number=1,
                        type=descriptor_pb2.FieldDescriptorProto.TYPE_STRING,
                    ),
                    descriptor_pb2.FieldDescriptorProto(
                        name="width",
                        number=2,
                        type=descriptor_pb2.FieldDescriptorProto.TYPE_UINT32,
                    ),
                ],
            )
        ],
    )


def _message_class(file_descriptor: descriptor_pb2.FileDescriptorProto, name: str) -> type:
    """Builds the Python class of the message `name` in `file_descriptor`."""
    pool = descriptor_pool.DescriptorPool()
    pool.Add(file_descriptor)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName(name))


def _encode_cdr(schema_text: str, message: dict[str, object]) -> bytes:
    """Encodes a message with builtin Time and Duration types in place of ROS 1 types."""
    schema_name = "test_msgs/msg/Stamp"
    rewritten = decoding._rewrite_ros1_time_types(schema_text=schema_text)
    encoder = serialize_dynamic(schema_name, rewritten)[schema_name]
    return encoder(message)
