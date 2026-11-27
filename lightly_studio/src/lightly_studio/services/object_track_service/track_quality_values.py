"""Compute per-tick values of a cuboid track to check that the track is plausible."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from lightly_studio.models.track_quality import TrackQualityTickView

Vector3 = tuple[float, float, float]
QuaternionXYZW = tuple[float, float, float, float]

_NANOSECONDS_PER_SECOND = 1e9
_PERCENT = 100.0
_HALF_TURN_DEGREES = 180.0
_FULL_TURN_DEGREES = 360.0


@dataclass(frozen=True)
class QualityCuboid:
    """A stored cuboid of a track, in the frame in which the values are computed.

    The rotation is a unit quaternion x, y, z, w.
    """

    seq_number: int
    annotation_id: UUID
    timestamp_ns: int | None
    center: Vector3
    size: Vector3
    rotation: QuaternionXYZW


def yaw_degrees(rotation: QuaternionXYZW) -> float:
    """Return the rotation around the z axis (z up) of a unit quaternion in degrees."""
    x, y, z, w = rotation
    return math.degrees(math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z)))


def compute_values(cuboids: Sequence[QualityCuboid]) -> list[TrackQualityTickView]:
    """Compare each cuboid with the previous one.

    Args:
        cuboids: Stored cuboids of one track, sorted by `seq_number`.

    Returns:
        One entry for each pair of consecutive cuboids, attached to the second cuboid.
    """
    return [
        TrackQualityTickView(
            seq_number=current.seq_number,
            annotation_id=current.annotation_id,
            speed_mps=_speed_mps(previous=previous, current=current),
            size_change_percent=_size_change_percent(previous=previous, current=current),
            heading_change_degrees=_heading_change_degrees(previous=previous, current=current),
        )
        for previous, current in zip(cuboids, cuboids[1:])
    ]


def _speed_mps(previous: QualityCuboid, current: QualityCuboid) -> float | None:
    if previous.timestamp_ns is None or current.timestamp_ns is None:
        return None
    duration_ns = current.timestamp_ns - previous.timestamp_ns
    if duration_ns <= 0:
        return None
    distance = math.dist(previous.center, current.center)
    return distance / (duration_ns / _NANOSECONDS_PER_SECOND)


def _size_change_percent(previous: QualityCuboid, current: QualityCuboid) -> float:
    changes = [
        abs(current_dimension - previous_dimension) / previous_dimension
        for previous_dimension, current_dimension in zip(previous.size, current.size)
        if previous_dimension > 0
    ]
    return max(changes, default=0.0) * _PERCENT


def _heading_change_degrees(previous: QualityCuboid, current: QualityCuboid) -> float:
    difference = yaw_degrees(rotation=current.rotation) - yaw_degrees(rotation=previous.rotation)
    return abs(((difference + _HALF_TURN_DEGREES) % _FULL_TURN_DEGREES) - _HALF_TURN_DEGREES)
