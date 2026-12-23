"""Tests for calibration."""

from __future__ import annotations

from lightly_studio.core.mcap.reader import calibration
from lightly_studio.core.mcap.type_definitions import StaticTransform

# The window is 100 ms on each side of the capture time.
WINDOW_NS = 100_000_000
# Before its first edge and after its last edge, a child frame keeps its pose for 1 s.
HOLD_NS = 1_000_000_000
TIMESTAMP_NS = 10_000_000_000


def test_closest_dynamic_transforms() -> None:
    result = calibration.closest_dynamic_transforms(
        edges=[
            _edge(child_frame_id="base_link", timestamp_ns=TIMESTAMP_NS - 50_000_000),
            _edge(child_frame_id="base_link", timestamp_ns=TIMESTAMP_NS + 20_000_000),
            _edge(child_frame_id="odom", timestamp_ns=TIMESTAMP_NS + WINDOW_NS),
        ],
        timestamp_ns=TIMESTAMP_NS,
    )

    assert [(edge.child_frame_id, edge.timestamp_ns) for edge in result] == [
        ("base_link", TIMESTAMP_NS + 20_000_000),
        ("odom", TIMESTAMP_NS + WINDOW_NS),
    ]


def test_closest_dynamic_transforms__gap_is_not_held() -> None:
    # The child frame has edges on both sides of the time, so it is in a gap of its edges.
    result = calibration.closest_dynamic_transforms(
        edges=[
            _edge(child_frame_id="odom", timestamp_ns=TIMESTAMP_NS - WINDOW_NS - 1),
            _edge(child_frame_id="odom", timestamp_ns=TIMESTAMP_NS + WINDOW_NS + 1),
        ],
        timestamp_ns=TIMESTAMP_NS,
    )

    assert result == []


def test_closest_dynamic_transforms__before_first_edge() -> None:
    result = calibration.closest_dynamic_transforms(
        edges=[
            _edge(child_frame_id="odom", timestamp_ns=TIMESTAMP_NS + HOLD_NS),
            _edge(child_frame_id="odom", timestamp_ns=TIMESTAMP_NS + HOLD_NS + 10_000_000),
        ],
        timestamp_ns=TIMESTAMP_NS,
    )

    assert [edge.timestamp_ns for edge in result] == [TIMESTAMP_NS + HOLD_NS]


def test_closest_dynamic_transforms__after_last_edge() -> None:
    result = calibration.closest_dynamic_transforms(
        edges=[_edge(child_frame_id="odom", timestamp_ns=TIMESTAMP_NS - HOLD_NS)],
        timestamp_ns=TIMESTAMP_NS,
    )

    assert [edge.timestamp_ns for edge in result] == [TIMESTAMP_NS - HOLD_NS]


def test_closest_dynamic_transforms__first_edge_too_late() -> None:
    result = calibration.closest_dynamic_transforms(
        edges=[_edge(child_frame_id="odom", timestamp_ns=TIMESTAMP_NS + HOLD_NS + 1)],
        timestamp_ns=TIMESTAMP_NS,
    )

    assert result == []


def _edge(child_frame_id: str, timestamp_ns: int) -> StaticTransform:
    """Builds an edge from `map` to a child frame at a capture time."""
    return StaticTransform(
        parent_frame_id="map",
        child_frame_id=child_frame_id,
        translation=(0.0, 0.0, 0.0),
        rotation=(0.0, 0.0, 0.0, 1.0),
        timestamp_ns=timestamp_ns,
    )
