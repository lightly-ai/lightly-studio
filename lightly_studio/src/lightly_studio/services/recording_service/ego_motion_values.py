"""Compute per-tick motion values of the ego frame from its world poses."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from lightly_studio.models.ego_motion import EgoMotionTickView

Vector3 = tuple[float, float, float]
QuaternionXYZW = tuple[float, float, float, float]

_NANOSECONDS_PER_SECOND = 1e9
_HALF_TURN_DEGREES = 180.0
_FULL_TURN_DEGREES = 360.0


@dataclass(frozen=True)
class EgoPose:
    """The pose of the ego frame in the world frame at a capture time.

    The rotation is a unit quaternion x, y, z, w.
    """

    timestamp_ns: int
    position: Vector3
    rotation: QuaternionXYZW


@dataclass(frozen=True)
class EgoTick:
    """A tick of the sequence with the ego pose at its capture time, if there is one."""

    seq_number: int
    pose: EgoPose | None


def compute_values(ticks: Sequence[EgoTick]) -> list[EgoMotionTickView]:
    """Compute the motion values of each tick.

    Speed and yaw rate compare a pose with the pose of the previous tick.

    Args:
        ticks: The ticks of one sequence, sorted by `seq_number`.

    Returns:
        One entry for each tick, in the order of `ticks`.
    """
    previous_poses: list[EgoPose | None] = [None, *(tick.pose for tick in ticks[:-1])]
    return [
        _tick_values(seq_number=tick.seq_number, previous=previous, current=tick.pose)
        for previous, tick in zip(previous_poses, ticks)
    ]


def _tick_values(
    seq_number: int, previous: EgoPose | None, current: EgoPose | None
) -> EgoMotionTickView:
    if current is None:
        return EgoMotionTickView(
            seq_number=seq_number,
            speed_mps=None,
            yaw_rate_degrees_per_second=None,
            roll_degrees=None,
            pitch_degrees=None,
            height_m=None,
        )
    roll, pitch, _ = _roll_pitch_yaw_degrees(rotation=current.rotation)
    return EgoMotionTickView(
        seq_number=seq_number,
        speed_mps=_speed_mps(previous=previous, current=current),
        yaw_rate_degrees_per_second=_yaw_rate_degrees_per_second(
            previous=previous, current=current
        ),
        roll_degrees=roll,
        pitch_degrees=pitch,
        height_m=current.position[2],
    )


def _speed_mps(previous: EgoPose | None, current: EgoPose) -> float | None:
    duration_s = _duration_s(previous=previous, current=current)
    if previous is None or duration_s is None:
        return None
    distance = math.dist(previous.position[:2], current.position[:2])
    return distance / duration_s


def _yaw_rate_degrees_per_second(previous: EgoPose | None, current: EgoPose) -> float | None:
    duration_s = _duration_s(previous=previous, current=current)
    if previous is None or duration_s is None:
        return None
    _, _, previous_yaw = _roll_pitch_yaw_degrees(rotation=previous.rotation)
    _, _, current_yaw = _roll_pitch_yaw_degrees(rotation=current.rotation)
    return _wrap_degrees(current_yaw - previous_yaw) / duration_s


def _duration_s(previous: EgoPose | None, current: EgoPose) -> float | None:
    if previous is None:
        return None
    duration_ns = current.timestamp_ns - previous.timestamp_ns
    if duration_ns <= 0:
        return None
    return duration_ns / _NANOSECONDS_PER_SECOND


def _roll_pitch_yaw_degrees(rotation: QuaternionXYZW) -> tuple[float, float, float]:
    """Return the intrinsic z-y'-x'' Euler angles of a unit quaternion, z up."""
    x, y, z, w = rotation
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    pitch = math.asin(max(-1.0, min(1.0, 2.0 * (w * y - z * x))))
    yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    return math.degrees(roll), math.degrees(pitch), math.degrees(yaw)


def _wrap_degrees(angle: float) -> float:
    """Wrap an angle to [-180, 180)."""
    return (angle + _HALF_TURN_DEGREES) % _FULL_TURN_DEGREES - _HALF_TURN_DEGREES
