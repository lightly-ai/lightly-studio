"""The dependencies of the export routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from lightly_studio.export.frame_marker import FrameMarker


def get_scene_update_frame_marker() -> FrameMarker | None:
    """Returns the frame marker of the SceneUpdate export.

    The default returns `None`: the export adds no frame tags and no metadata records.
    """
    return None


SceneUpdateFrameMarkerDep = Annotated[FrameMarker | None, Depends(get_scene_update_frame_marker)]
