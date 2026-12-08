"""Reads a Foxglove PointCloud message as a PointCloud2 message.

The point cloud services read the PointCloud2 layout. A Foxglove PointCloud has the
same packed points, but it names the fields differently, numbers the field types
differently, and has a pose of the points in its frame.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.spatial.transform import Rotation

from lightly_studio.core.mcap import message_fields

# Maps the Foxglove `NumericType` of a field to the ROS `PointField` datatype.
_ROS_DATATYPE_BY_FOXGLOVE_TYPE = {
    1: 2,  # UINT8
    2: 1,  # INT8
    3: 4,  # UINT16
    4: 3,  # INT16
    5: 6,  # UINT32
    6: 5,  # INT32
    7: 7,  # FLOAT32
    8: 8,  # FLOAT64
}
# Not a ROS `PointField` datatype, so the field is reported as unsupported.
_UNKNOWN_DATATYPE = 0


def as_point_cloud2(message: object) -> object:
    """Returns a point cloud message in the PointCloud2 layout.

    A Foxglove PointCloud is one row of packed little-endian points. Its pose is not
    in the result: apply `pose_matrix` to the points.

    Args:
        message: A decoded PointCloud2 or Foxglove PointCloud message, or an
            equivalent mapping.

    Returns:
        `message` itself if it is not a Foxglove PointCloud. Otherwise a mapping with
        the PointCloud2 fields.
    """
    if not _is_foxglove_point_cloud(message=message):
        return message
    data = bytes(message_fields.require_field(message, ("data",)))
    point_stride = int(message_fields.require_field(message, ("point_stride",)))
    point_count = len(data) // point_stride if point_stride > 0 else 0
    return {
        "header": {"frame_id": str(message_fields.require_field(message, ("frame_id",)))},
        "width": point_count,
        "height": 1,
        "point_step": point_stride,
        "row_step": point_count * point_stride,
        "is_bigendian": False,
        "data": data,
        "fields": [
            _as_point_field(field=field)
            for field in message_fields.require_field(message, ("fields",))
        ],
    }


def pose_matrix(message: object) -> NDArray[np.float64] | None:
    """Returns the pose of the points of a Foxglove PointCloud in its frame.

    Args:
        message: A decoded PointCloud2 or Foxglove PointCloud message, or an
            equivalent mapping.

    Returns:
        The 4x4 homogeneous matrix that maps the points to the frame of the message.
        `None` if the pose is the identity, or the message is not a Foxglove
        PointCloud. An orientation of zero length is the identity, because protobuf
        reads an orientation that is not set as zeros.
    """
    if not _is_foxglove_point_cloud(message=message):
        return None
    pose = message_fields.require_field(message, ("pose",))
    position = message_fields.require_field(pose, ("position",))
    orientation = message_fields.require_field(pose, ("orientation",))
    translation = np.array([_float(position, "x"), _float(position, "y"), _float(position, "z")])
    quaternion = np.array(
        [
            _float(orientation, "x"),
            _float(orientation, "y"),
            _float(orientation, "z"),
            _float(orientation, "w"),
        ]
    )
    matrix = np.eye(4, dtype=np.float64)
    if np.linalg.norm(quaternion) > 0.0:
        matrix[:3, :3] = Rotation.from_quat(quat=quaternion).as_matrix()
    matrix[:3, 3] = translation
    if np.allclose(matrix, np.eye(4)):
        return None
    return matrix


def _is_foxglove_point_cloud(message: object) -> bool:
    """Returns whether a message has the Foxglove PointCloud fields."""
    return message_fields.get_field(message, ("point_stride",)) is not None


def _as_point_field(field: Any) -> dict[str, object]:
    """Returns a Foxglove PackedElementField as a PointField with one element."""
    foxglove_type = int(message_fields.require_field(field, ("type",)))
    return {
        "name": str(message_fields.require_field(field, ("name",))),
        "offset": int(message_fields.require_field(field, ("offset",))),
        "datatype": _ROS_DATATYPE_BY_FOXGLOVE_TYPE.get(foxglove_type, _UNKNOWN_DATATYPE),
        "count": 1,
    }


def _float(message: Any, name: str) -> float:
    """Returns a numeric field of a decoded message as a float."""
    return float(message_fields.require_field(message, (name,)))
