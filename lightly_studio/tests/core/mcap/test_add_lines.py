from __future__ import annotations

from lightly_studio.core.mcap import add_lines
from lightly_studio.core.mcap.add_lines import LinesLabel

_LINE_STRIP = 0
_LINE_LIST = 2


def test_lines_label() -> None:
    # A line list of two segments, moved 1 m along x by its pose, and a strip of two points.
    entity = {
        "timestamp": {"sec": 2, "nanosec": 5},
        "frame_id": "pelvis",
        "lines": [
            {
                "type": _LINE_LIST,
                "pose": {
                    "position": {"x": 1.0, "y": 0.0, "z": 0.0},
                    "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
                },
                "points": [_point(0, 0, 0), _point(0, 1, 0), _point(0, 0, 1), _point(0, 1, 1)],
            },
            {"type": _LINE_STRIP, "points": [_point(5, 5, 5), _point(6, 6, 6)]},
        ],
    }

    assert add_lines._lines_label(entity=entity) == LinesLabel(
        timestamp_ns=2_000_000_005,
        frame_id="pelvis",
        segments=[
            ((1.0, 0.0, 0.0), (1.0, 1.0, 0.0)),
            ((1.0, 0.0, 1.0), (1.0, 1.0, 1.0)),
            ((5.0, 5.0, 5.0), (6.0, 6.0, 6.0)),
        ],
    )


def test_lines_label__no_lines() -> None:
    entity = {"timestamp": {"sec": 2, "nanosec": 5}, "frame_id": "pelvis", "lines": []}

    assert add_lines._lines_label(entity=entity) is None


def _point(x: float, y: float, z: float) -> dict[str, float]:
    return {"x": x, "y": y, "z": z}
