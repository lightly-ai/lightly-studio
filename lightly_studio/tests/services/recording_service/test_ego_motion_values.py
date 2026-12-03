from __future__ import annotations

import math

import pytest

from lightly_studio.services.recording_service import ego_motion_values
from lightly_studio.services.recording_service.ego_motion_values import EgoPose, EgoTick

_SECOND_NS = 1_000_000_000
_NO_ROTATION = (0.0, 0.0, 0.0, 1.0)


def _yaw(degrees: float) -> tuple[float, float, float, float]:
    half = math.radians(degrees) / 2.0
    return (0.0, 0.0, math.sin(half), math.cos(half))


def _roll(degrees: float) -> tuple[float, float, float, float]:
    half = math.radians(degrees) / 2.0
    return (math.sin(half), 0.0, 0.0, math.cos(half))


def _pitch(degrees: float) -> tuple[float, float, float, float]:
    half = math.radians(degrees) / 2.0
    return (0.0, math.sin(half), 0.0, math.cos(half))


def _tick(
    seq_number: int,
    seconds: float,
    position: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation: tuple[float, float, float, float] = _NO_ROTATION,
) -> EgoTick:
    return EgoTick(
        seq_number=seq_number,
        pose=EgoPose(
            timestamp_ns=int(seconds * _SECOND_NS), position=position, rotation=rotation
        ),
    )


def test_compute_values__speed() -> None:
    # 3 m in x and 4 m in y in 2 s is 2.5 m/s. The change of z is not horizontal.
    ticks = [
        _tick(seq_number=0, seconds=0.0, position=(0.0, 0.0, 0.0)),
        _tick(seq_number=1, seconds=2.0, position=(3.0, 4.0, 7.0)),
    ]

    values = ego_motion_values.compute_values(ticks=ticks)

    assert [value.speed_mps for value in values] == [None, pytest.approx(2.5)]


def test_compute_values__yaw_rate() -> None:
    ticks = [
        _tick(seq_number=0, seconds=0.0, rotation=_yaw(degrees=10.0)),
        _tick(seq_number=1, seconds=0.5, rotation=_yaw(degrees=30.0)),
    ]

    values = ego_motion_values.compute_values(ticks=ticks)

    assert values[0].yaw_rate_degrees_per_second is None
    assert values[1].yaw_rate_degrees_per_second == pytest.approx(40.0)


def test_compute_values__yaw_rate_across_the_half_turn() -> None:
    # From 170° to -170° is a turn of +20°, not -340°.
    ticks = [
        _tick(seq_number=0, seconds=0.0, rotation=_yaw(degrees=170.0)),
        _tick(seq_number=1, seconds=1.0, rotation=_yaw(degrees=-170.0)),
    ]

    values = ego_motion_values.compute_values(ticks=ticks)

    assert values[1].yaw_rate_degrees_per_second == pytest.approx(20.0)


@pytest.mark.parametrize(
    ("rotation", "expected_roll", "expected_pitch"),
    [
        (_roll(degrees=5.0), 5.0, 0.0),
        (_pitch(degrees=-3.0), 0.0, -3.0),
    ],
)
def test_compute_values__roll_and_pitch(
    rotation: tuple[float, float, float, float], expected_roll: float, expected_pitch: float
) -> None:
    values = ego_motion_values.compute_values(
        ticks=[_tick(seq_number=0, seconds=0.0, rotation=rotation)]
    )

    assert values[0].roll_degrees == pytest.approx(expected_roll)
    assert values[0].pitch_degrees == pytest.approx(expected_pitch, abs=1e-9)


def test_compute_values__height() -> None:
    values = ego_motion_values.compute_values(
        ticks=[_tick(seq_number=0, seconds=0.0, position=(1.0, 2.0, 0.4))]
    )

    assert values[0].height_m == pytest.approx(0.4)


def test_compute_values__tick_without_pose() -> None:
    ticks = [
        _tick(seq_number=0, seconds=0.0),
        EgoTick(seq_number=1, pose=None),
        _tick(seq_number=2, seconds=2.0, position=(2.0, 0.0, 0.0)),
    ]

    values = ego_motion_values.compute_values(ticks=ticks)

    assert [value.seq_number for value in values] == [0, 1, 2]
    assert values[1].speed_mps is None
    assert values[1].height_m is None
    # The previous tick has no pose, so there is nothing to compare with.
    assert values[2].speed_mps is None
    assert values[2].height_m == pytest.approx(0.0)


def test_compute_values__same_timestamp() -> None:
    ticks = [
        _tick(seq_number=0, seconds=1.0),
        _tick(seq_number=1, seconds=1.0, position=(1.0, 0.0, 0.0)),
    ]

    values = ego_motion_values.compute_values(ticks=ticks)

    assert values[1].speed_mps is None
    assert values[1].yaw_rate_degrees_per_second is None


def test_compute_values__empty() -> None:
    assert ego_motion_values.compute_values(ticks=[]) == []
