"""Find the frame of the moving platform in the dynamic transforms of a recording."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from lightly_studio.core.mcap.type_definitions import StaticTransform


def find_ego_frame_id(dynamic_transforms: Sequence[StaticTransform]) -> str | None:
    """Return the frame at the end of the chain of dynamic transforms.

    In a chain such as `map -> odom -> base`, the last child (`base`) is the frame of
    the moving platform. A frame that is the parent of another dynamic edge is not a
    candidate. With more candidates, the frame with the most edges is used, then the
    first frame id in sort order.

    Args:
        dynamic_transforms: The dynamic edges of a recording.

    Returns:
        The ego frame id, or `None` if there are no dynamic edges.
    """
    parent_frame_ids = {edge.parent_frame_id for edge in dynamic_transforms}
    edge_counts = Counter(
        edge.child_frame_id
        for edge in dynamic_transforms
        if edge.child_frame_id not in parent_frame_ids
    )
    if not edge_counts:
        return None
    return min(edge_counts, key=lambda frame_id: (-edge_counts[frame_id], frame_id))
