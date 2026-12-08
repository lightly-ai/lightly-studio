"""Tests for encoding a decoded point cloud message."""

from __future__ import annotations

import io
import struct
from uuid import uuid4

import pyarrow as pa
from pyarrow import ipc
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.mcap.reader import McapFileReader
from lightly_studio.core.mcap.type_definitions import DecodedMessage
from lightly_studio.services.recording_service import encode_point_cloud_message

_FOXGLOVE_FLOAT32 = 7


def test_encode_point_cloud_message__foxglove_pose(mocker: MockerFixture) -> None:
    message = DecodedMessage(
        channel_id=3,
        topic="/points",
        log_time_ns=100,
        schema_name="foxglove.PointCloud",
        decoded_message={
            "frame_id": "camera",
            # Moves the points by 10 m along x, without a rotation.
            "pose": {
                "position": {"x": 10.0, "y": 0.0, "z": 0.0},
                "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
            },
            "point_stride": 12,
            "fields": [
                {"name": name, "offset": index * 4, "type": _FOXGLOVE_FLOAT32}
                for index, name in enumerate(("x", "y", "z"))
            ],
            "data": struct.pack("<fff", 1.0, 2.0, 3.0),
        },
    )

    data = encode_point_cloud_message.encode_point_cloud_message(
        session=mocker.MagicMock(spec=Session),
        reader=mocker.MagicMock(spec=McapFileReader),
        recording_id=uuid4(),
        message=message,
        target_frame_id=None,
        static_transforms=[],
    )

    with ipc.open_stream(io.BytesIO(data)) as stream:
        table: pa.Table = stream.read_all()
    assert table.column("x").to_pylist() == [11.0]
    assert table.column("y").to_pylist() == [2.0]
    assert table.column("z").to_pylist() == [3.0]
    assert table.schema.metadata[b"frame_id"] == b"camera"
