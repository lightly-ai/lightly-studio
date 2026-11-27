from __future__ import annotations

import math
from uuid import uuid4

import pytest

from lightly_studio.services.object_track_service import track_quality_values
from lightly_studio.services.object_track_service.track_quality_values import QualityCuboid


def _cuboid(
    seq_number: int,
    timestamp_ns: int | None,
    x: float = 0.0,
    size: tuple[float, float, float] = (4.0, 2.0, 1.5),
    yaw: float = 0.0,
) -> QualityCuboid:
    half_yaw = math.radians(yaw) / 2
    return QualityCuboid(
        seq_number=seq_number,
        annotation_id=uuid4(),
        timestamp_ns=timestamp_ns,
        center=(x, 0.0, 0.0),
        size=size,
        rotation=(0.0, 0.0, math.sin(half_yaw), math.cos(half_yaw)),
    )


def test_compute_values__speed() -> None:
    values = track_quality_values.compute_values(
        cuboids=[_cuboid(0, 0, x=0.0), _cuboid(1, 500_000_000, x=5.0)]
    )
    assert [v.seq_number for v in values] == [1]
    assert values[0].speed_mps == pytest.approx(10.0)


def test_compute_values__attaches_annotation_id_of_second_cuboid() -> None:
    first, second = _cuboid(0, 0), _cuboid(1, 100)
    values = track_quality_values.compute_values(cuboids=[first, second])
    assert values[0].annotation_id == second.annotation_id


def test_compute_values__first_cuboid_has_no_values() -> None:
    assert track_quality_values.compute_values(cuboids=[_cuboid(0, 0)]) == []


def test_compute_values__speed_none_for_missing_or_equal_timestamps() -> None:
    values = track_quality_values.compute_values(
        cuboids=[_cuboid(0, None), _cuboid(1, 100, x=1.0), _cuboid(2, 100, x=2.0)]
    )
    assert [v.speed_mps for v in values] == [None, None]


def test_compute_values__size_change_is_largest_relative_dimension_change() -> None:
    values = track_quality_values.compute_values(
        cuboids=[_cuboid(0, 0), _cuboid(1, 100, size=(5.0, 2.1, 1.5))]
    )
    assert values[0].size_change_percent == pytest.approx(25.0)


def test_compute_values__size_change_skips_zero_dimension() -> None:
    values = track_quality_values.compute_values(
        cuboids=[_cuboid(0, 0, size=(4.0, 0.0, 1.5)), _cuboid(1, 100, size=(4.0, 1.0, 1.5))]
    )
    assert values[0].size_change_percent == pytest.approx(0.0)


def test_compute_values__heading_change_wraps() -> None:
    values = track_quality_values.compute_values(
        cuboids=[_cuboid(0, 0, yaw=179.0), _cuboid(1, 100, yaw=-179.0)]
    )
    assert values[0].heading_change_degrees == pytest.approx(2.0)


def test_compute_values__heading_flip() -> None:
    values = track_quality_values.compute_values(
        cuboids=[_cuboid(0, 0, yaw=0.0), _cuboid(1, 100, yaw=180.0)]
    )
    assert values[0].heading_change_degrees == pytest.approx(180.0)


def test_yaw_degrees() -> None:
    rotation = (0.0, 0.0, math.sin(math.radians(45)), math.cos(math.radians(45)))
    assert track_quality_values.yaw_degrees(rotation=rotation) == pytest.approx(90.0)
