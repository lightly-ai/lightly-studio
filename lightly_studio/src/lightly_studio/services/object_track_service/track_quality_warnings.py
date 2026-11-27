"""Flag implausible values of a cuboid track."""

from __future__ import annotations

import statistics
from collections.abc import Callable, Sequence

from lightly_studio.models.track_quality import (
    TrackQualityTickView,
    TrackQualityWarningRule,
    TrackQualityWarningView,
)

MEDIAN_FACTOR = 3.0
MIN_VALUES_FOR_MEDIAN = 3
SPEED_FLOOR_MPS = 2.0
SIZE_CHANGE_FLOOR_PERCENT = 10.0
HEADING_SPIKE_FLOOR_DEGREES = 20.0
HEADING_FLIP_DEGREES = 150.0
MAX_GAP_TICKS = 5


def find_warnings(
    values: Sequence[TrackQualityTickView],
    covered_seq_numbers: Sequence[int],
) -> list[TrackQualityWarningView]:
    """Find the ticks of a track whose values are physically implausible.

    Args:
        values: Per-tick values of the stored cuboids of one track.
        covered_seq_numbers: Ticks with any cuboid of the track, stored or interpolated.

    Returns:
        Warnings sorted by `seq_number`, then by rule.
    """
    warnings = [
        *_speed_spike_warnings(values),
        *_size_change_warnings(values),
        *_heading_flip_warnings(values),
        *_heading_spike_warnings(values),
        *_gap_warnings(covered_seq_numbers),
    ]
    return sorted(warnings, key=lambda warning: (warning.seq_number, warning.rule.value))


def _speed_spike_warnings(values: Sequence[TrackQualityTickView]) -> list[TrackQualityWarningView]:
    speeds = [(tick, tick.speed_mps) for tick in values if tick.speed_mps is not None]
    return _median_warnings(
        rule=TrackQualityWarningRule.SPEED_SPIKE,
        measured=speeds,
        is_spike=lambda value, median: (
            value > MEDIAN_FACTOR * median and value - median > SPEED_FLOOR_MPS
        ),
    )


def _size_change_warnings(values: Sequence[TrackQualityTickView]) -> list[TrackQualityWarningView]:
    return _median_warnings(
        rule=TrackQualityWarningRule.SIZE_CHANGE,
        measured=[(tick, tick.size_change_percent) for tick in values],
        is_spike=lambda value, median: (
            value > MEDIAN_FACTOR * median and value > SIZE_CHANGE_FLOOR_PERCENT
        ),
    )


def _heading_flip_warnings(values: Sequence[TrackQualityTickView]) -> list[TrackQualityWarningView]:
    return [
        _point_warning(TrackQualityWarningRule.HEADING_FLIP, tick, tick.heading_change_degrees)
        for tick in values
        if tick.heading_change_degrees >= HEADING_FLIP_DEGREES
    ]


def _heading_spike_warnings(
    values: Sequence[TrackQualityTickView],
) -> list[TrackQualityWarningView]:
    return _median_warnings(
        rule=TrackQualityWarningRule.HEADING_SPIKE,
        measured=[(tick, tick.heading_change_degrees) for tick in values],
        is_spike=lambda value, median: (
            value > MEDIAN_FACTOR * median
            and value > HEADING_SPIKE_FLOOR_DEGREES
            and value < HEADING_FLIP_DEGREES
        ),
    )


def _gap_warnings(covered_seq_numbers: Sequence[int]) -> list[TrackQualityWarningView]:
    covered = sorted(covered_seq_numbers)
    return [
        TrackQualityWarningView(
            rule=TrackQualityWarningRule.GAP,
            seq_number=before + 1,
            end_seq_number=after - 1,
            value=float(after - before - 1),
        )
        for before, after in zip(covered, covered[1:])
        if after - before - 1 > MAX_GAP_TICKS
    ]


def _median_warnings(
    rule: TrackQualityWarningRule,
    measured: Sequence[tuple[TrackQualityTickView, float]],
    is_spike: Callable[[float, float], bool],
) -> list[TrackQualityWarningView]:
    if len(measured) < MIN_VALUES_FOR_MEDIAN:
        return []
    median = statistics.median(value for _, value in measured)
    return [
        _point_warning(rule, tick, value) for tick, value in measured if is_spike(value, median)
    ]


def _point_warning(
    rule: TrackQualityWarningRule, tick: TrackQualityTickView, value: float
) -> TrackQualityWarningView:
    return TrackQualityWarningView(
        rule=rule,
        seq_number=tick.seq_number,
        end_seq_number=tick.seq_number,
        value=value,
    )
