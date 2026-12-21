"""Tests for the export dependencies."""

from __future__ import annotations

from lightly_studio.api.dependencies import export


def test_get_scene_update_frame_marker() -> None:
    assert export.get_scene_update_frame_marker() is None
