from __future__ import annotations

from uuid import uuid4

from lightly_studio.models.track_quality import (
    TrackQualityTickView,
    TrackQualityWarningRule,
)
from lightly_studio.services.object_track_service import track_quality_warnings


def _tick(
    seq_number: int,
    speed: float | None = 10.0,
    size: float = 1.0,
    heading: float = 1.0,
) -> TrackQualityTickView:
    return TrackQualityTickView(
        seq_number=seq_number,
        annotation_id=uuid4(),
        speed_mps=speed,
        size_change_percent=size,
        heading_change_degrees=heading,
    )


def test_find_warnings__speed_spike() -> None:
    values = [_tick(1), _tick(2), _tick(3), _tick(4, speed=40.0)]

    warnings = track_quality_warnings.find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4])

    assert [(w.rule, w.seq_number, w.value) for w in warnings] == [
        (TrackQualityWarningRule.SPEED_SPIKE, 4, 40.0)
    ]


def test_find_warnings__slow_object_is_not_flagged() -> None:
    values = [_tick(1, speed=0.1), _tick(2, speed=0.1), _tick(3, speed=0.1), _tick(4, speed=1.5)]

    assert track_quality_warnings.find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4]) == []


def test_find_warnings__median_rules_need_three_values() -> None:
    values = [_tick(1, speed=1.0, size=1.0), _tick(2, speed=50.0, size=80.0)]

    assert track_quality_warnings.find_warnings(values, covered_seq_numbers=[0, 1, 2]) == []


def test_find_warnings__size_change() -> None:
    values = [_tick(1), _tick(2), _tick(3), _tick(4, size=38.0)]

    warnings = track_quality_warnings.find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4])

    assert [w.rule for w in warnings] == [TrackQualityWarningRule.SIZE_CHANGE]


def test_find_warnings__heading_flip_without_median() -> None:
    warnings = track_quality_warnings.find_warnings(
        [_tick(1, heading=178.0)], covered_seq_numbers=[0, 1]
    )

    assert [(w.rule, w.value) for w in warnings] == [(TrackQualityWarningRule.HEADING_FLIP, 178.0)]


def test_find_warnings__heading_spike_below_flip() -> None:
    values = [_tick(1), _tick(2), _tick(3), _tick(4, heading=45.0)]

    warnings = track_quality_warnings.find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4])

    assert [w.rule for w in warnings] == [TrackQualityWarningRule.HEADING_SPIKE]


def test_find_warnings__gap() -> None:
    warnings = track_quality_warnings.find_warnings([], covered_seq_numbers=[0, 1, 8])

    assert [(w.rule, w.seq_number, w.end_seq_number, w.value) for w in warnings] == [
        (TrackQualityWarningRule.GAP, 2, 7, 6.0)
    ]


def test_find_warnings__gap_of_five_is_allowed() -> None:
    assert track_quality_warnings.find_warnings([], covered_seq_numbers=[0, 6]) == []
