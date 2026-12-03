from __future__ import annotations

from lightly_studio.core.mcap.type_definitions import StaticTransform
from lightly_studio.services.recording_service import ego_frame


def _edge(parent: str, child: str, timestamp_ns: int = 0) -> StaticTransform:
    return StaticTransform(
        parent_frame_id=parent,
        child_frame_id=child,
        translation=(0.0, 0.0, 0.0),
        rotation=(0.0, 0.0, 0.0, 1.0),
        timestamp_ns=timestamp_ns,
    )


def test_find_ego_frame_id() -> None:
    edges = [_edge(parent="odom", child="base", timestamp_ns=t) for t in (0, 1)]

    assert ego_frame.find_ego_frame_id(dynamic_transforms=edges) == "base"


def test_find_ego_frame_id__chain() -> None:
    edges = [_edge(parent="map", child="odom"), _edge(parent="odom", child="base")]

    assert ego_frame.find_ego_frame_id(dynamic_transforms=edges) == "base"


def test_find_ego_frame_id__most_edges() -> None:
    edges = [
        _edge(parent="odom", child="arm", timestamp_ns=0),
        _edge(parent="odom", child="base", timestamp_ns=0),
        _edge(parent="odom", child="base", timestamp_ns=1),
    ]

    assert ego_frame.find_ego_frame_id(dynamic_transforms=edges) == "base"


def test_find_ego_frame_id__same_number_of_edges() -> None:
    edges = [_edge(parent="odom", child="zeta"), _edge(parent="odom", child="alpha")]

    assert ego_frame.find_ego_frame_id(dynamic_transforms=edges) == "alpha"


def test_find_ego_frame_id__no_edges() -> None:
    assert ego_frame.find_ego_frame_id(dynamic_transforms=[]) is None
