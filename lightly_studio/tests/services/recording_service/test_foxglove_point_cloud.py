"""Tests for reading Foxglove PointCloud messages as PointCloud2 messages."""

from __future__ import annotations

import io
import struct

import numpy as np
import pyarrow as pa
import pytest
from pyarrow import ipc

from lightly_studio.core.mcap.errors import McapAccessError
from lightly_studio.services.recording_service import foxglove_point_cloud, serialize_point_cloud

# The Foxglove `NumericType` values.
_FOXGLOVE_UINT8 = 1
_FOXGLOVE_INT16 = 4
_FOXGLOVE_FLOAT32 = 7

# The ROS `PointField` datatype values.
_ROS_UINT8 = 2
_ROS_INT16 = 3
_ROS_FLOAT32 = 7


def test_as_point_cloud2() -> None:
    message = _foxglove_point_cloud(
        data=struct.pack("<fffB", 1.0, 2.0, 3.0, 200) + struct.pack("<fffB", 4.0, 5.0, 6.0, 100),
        point_stride=13,
        fields=[*_xyz_fields(), _field(name="intensity", offset=12, numeric_type=_FOXGLOVE_UINT8)],
    )

    point_cloud = foxglove_point_cloud.as_point_cloud2(message=message)

    assert point_cloud == {
        "header": {"frame_id": "lidar"},
        "width": 2,
        "height": 1,
        "point_step": 13,
        "row_step": 26,
        "is_bigendian": False,
        "data": message["data"],
        "fields": [
            {"name": "x", "offset": 0, "datatype": _ROS_FLOAT32, "count": 1},
            {"name": "y", "offset": 4, "datatype": _ROS_FLOAT32, "count": 1},
            {"name": "z", "offset": 8, "datatype": _ROS_FLOAT32, "count": 1},
            {"name": "intensity", "offset": 12, "datatype": _ROS_UINT8, "count": 1},
        ],
    }


def test_as_point_cloud2__maps_numeric_types() -> None:
    message = _foxglove_point_cloud(
        data=b"",
        point_stride=2,
        fields=[_field(name="ring", offset=0, numeric_type=_FOXGLOVE_INT16)],
    )

    point_cloud = foxglove_point_cloud.as_point_cloud2(message=message)

    assert isinstance(point_cloud, dict)
    assert point_cloud["fields"] == [
        {"name": "ring", "offset": 0, "datatype": _ROS_INT16, "count": 1}
    ]


def test_as_point_cloud2__point_cloud2_unchanged() -> None:
    message = {"header": {"frame_id": "lidar"}, "width": 0}

    assert foxglove_point_cloud.as_point_cloud2(message=message) is message


def test_as_point_cloud2__serializes() -> None:
    message = _foxglove_point_cloud(
        data=struct.pack("<fff", 1.0, 2.0, 3.0), point_stride=12, fields=_xyz_fields()
    )

    payload = serialize_point_cloud.serialize_point_cloud(
        message=foxglove_point_cloud.as_point_cloud2(message=message),
        channel_id=0,
        topic="/points",
        log_time_ns=0,
    )

    with ipc.open_stream(io.BytesIO(payload.data)) as stream:
        table: pa.Table = stream.read_all()
    assert table.column("x").to_pylist() == [1.0]
    assert table.column("z").to_pylist() == [3.0]
    assert table.schema.metadata[b"frame_id"] == b"lidar"


def test_as_point_cloud2__zero_point_stride() -> None:
    message = _foxglove_point_cloud(data=b"\x00" * 12, point_stride=0, fields=_xyz_fields())

    with pytest.raises(McapAccessError, match="invalid row or point data dimensions"):
        serialize_point_cloud.serialize_point_cloud(
            message=foxglove_point_cloud.as_point_cloud2(message=message),
            channel_id=0,
            topic="/points",
            log_time_ns=0,
        )


def test_pose_matrix() -> None:
    # Rotates by 90 degrees around the z axis, then moves by 10 m along x.
    half_sqrt2 = float(np.sqrt(0.5))
    message = _foxglove_point_cloud(
        data=b"",
        point_stride=12,
        fields=_xyz_fields(),
        pose={
            "position": {"x": 10.0, "y": 0.0, "z": 0.0},
            "orientation": {"x": 0.0, "y": 0.0, "z": half_sqrt2, "w": half_sqrt2},
        },
    )

    matrix = foxglove_point_cloud.pose_matrix(message=message)

    assert matrix is not None
    np.testing.assert_allclose(
        matrix,
        [
            [0.0, -1.0, 0.0, 10.0],
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        atol=1e-12,
    )


@pytest.mark.parametrize(
    "orientation",
    [
        {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
        # Protobuf reads an orientation that is not set as zeros.
        {"x": 0.0, "y": 0.0, "z": 0.0, "w": 0.0},
    ],
)
def test_pose_matrix__identity(orientation: dict[str, float]) -> None:
    message = _foxglove_point_cloud(
        data=b"",
        point_stride=12,
        fields=_xyz_fields(),
        pose={"position": {"x": 0.0, "y": 0.0, "z": 0.0}, "orientation": orientation},
    )

    assert foxglove_point_cloud.pose_matrix(message=message) is None


def test_pose_matrix__point_cloud2() -> None:
    assert foxglove_point_cloud.pose_matrix(message={"header": {"frame_id": "lidar"}}) is None


def _foxglove_point_cloud(
    data: bytes,
    point_stride: int,
    fields: list[dict[str, object]],
    pose: dict[str, dict[str, float]] | None = None,
) -> dict[str, object]:
    return {
        "frame_id": "lidar",
        "pose": pose
        or {
            "position": {"x": 0.0, "y": 0.0, "z": 0.0},
            "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
        },
        "point_stride": point_stride,
        "fields": fields,
        "data": data,
    }


def _xyz_fields() -> list[dict[str, object]]:
    return [
        _field(name=name, offset=index * 4, numeric_type=_FOXGLOVE_FLOAT32)
        for index, name in enumerate(("x", "y", "z"))
    ]


def _field(name: str, offset: int, numeric_type: int) -> dict[str, object]:
    return {"name": name, "offset": offset, "type": numeric_type}
