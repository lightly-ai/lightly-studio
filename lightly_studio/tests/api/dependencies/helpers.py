"""Test doubles for the API dependencies."""

from __future__ import annotations

from fastapi import Query
from typing_extensions import override

from lightly_studio.api.dependencies.authorization import ActionBase, Policy
from lightly_studio.api.dependencies.identity import Identity
from lightly_studio.export.frame_marker import FrameMarker, FrameMarks
from tests.export.helpers import FakeFrameMarker


def get_deny_all_policy() -> Policy:
    """Returns a policy that denies every action. Use it to replace `get_policy`."""
    return _DenyAll()


def get_fake_frame_marker(tag: str | None = Query(None)) -> FrameMarker:
    """Returns a marker that tags the first frame with `tag` and drops its cuboids.

    Use it to replace `get_scene_update_frame_marker`. The `tag` query parameter shows that a
    replacement resolves its own parameters.
    """
    extra_tags = () if tag is None else (tag,)
    return FakeFrameMarker(
        marks_by_index={0: FrameMarks(extra_tags=extra_tags, writes_cuboids=False)}, records=[]
    )


class _DenyAll(Policy):
    @override
    def allows(self, identity: Identity, action: ActionBase) -> bool:
        return False
