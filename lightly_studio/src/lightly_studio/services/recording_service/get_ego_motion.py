"""Ego motion read operations."""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlmodel import Session

from lightly_studio.core.mcap import transforms
from lightly_studio.core.mcap.reader import calibration
from lightly_studio.models.ego_motion import EgoMotionView
from lightly_studio.models.mcap_group_sequence import McapGroupSequenceTable
from lightly_studio.models.mcap_sequence_ticks import TickView
from lightly_studio.services.recording_service import ego_frame, ego_motion_values
from lightly_studio.services.recording_service.ego_motion_values import EgoPose, EgoTick
from lightly_studio.services.recording_service.get_ticks import get_ticks
from lightly_studio.services.recording_service.load_dynamic_transforms import (
    load_dynamic_transforms_around,
)
from lightly_studio.services.recording_service.load_static_transforms import (
    load_static_transforms,
)
from lightly_studio.services.recording_service.world_poses import WorldPoses

_ORIGIN = (0.0, 0.0, 0.0)
_IDENTITY_ROTATION = (0.0, 0.0, 0.0, 1.0)


@dataclass(frozen=True)
class _EgoWorld:
    """The transforms to map the ego frame to the world frame."""

    world: WorldPoses
    ego_frame_id: str
    world_frame_id: str
    ego_timestamps_ns: list[int]
    """The capture times of the edges of the ego frame, sorted."""


def get_ego_motion(session: Session, dataset_id: UUID, sequence_id: UUID) -> EgoMotionView | None:
    """Return the motion of the ego frame at each tick of a sequence.

    The ego frame is the last child of the chain of dynamic transforms, see
    `ego_frame.find_ego_frame_id`. Its pose is mapped to the root of the transform
    tree. A tick has no pose when it has no timestamp, or when no edge of the ego
    frame is within `DYNAMIC_TRANSFORM_WINDOW_NS` of its timestamp.

    Args:
        session: The database session.
        dataset_id: The dataset the sequence must belong to.
        sequence_id: The sequence sample ID.

    Returns:
        The motion values, one entry for each tick. The frame ids are `None` and the
        values are empty when the recording has no dynamic transforms. `None` if the
        sequence does not exist or does not belong to `dataset_id`.
    """
    tick_list = get_ticks(session=session, dataset_id=dataset_id, sequence_id=sequence_id)
    if tick_list is None:
        return None
    ego_world = _load_ego_world(session=session, sequence_id=sequence_id, ticks=tick_list.ticks)
    if ego_world is None:
        return EgoMotionView(ego_frame_id=None, world_frame_id=None, values=[])
    ticks = [
        EgoTick(seq_number=tick.seq_number, pose=_ego_pose(tick=tick, ego_world=ego_world))
        for tick in tick_list.ticks
    ]
    return EgoMotionView(
        ego_frame_id=ego_world.ego_frame_id,
        world_frame_id=ego_world.world_frame_id,
        values=ego_motion_values.compute_values(ticks=ticks),
    )


def _load_ego_world(
    session: Session, sequence_id: UUID, ticks: Sequence[TickView]
) -> _EgoWorld | None:
    """Load the transforms of the time range of the ticks, or None without an ego frame."""
    timestamps = [tick.timestamp_ns for tick in ticks if tick.timestamp_ns is not None]
    sequence = session.get(McapGroupSequenceTable, sequence_id)
    if not timestamps or sequence is None:
        return None
    dynamic_transforms = load_dynamic_transforms_around(
        session=session,
        recording_id=sequence.recording_id,
        start_ns=min(timestamps),
        end_ns=max(timestamps),
    )
    if dynamic_transforms is None:
        return None
    ego_frame_id = ego_frame.find_ego_frame_id(dynamic_transforms=dynamic_transforms)
    if ego_frame_id is None:
        return None
    world = WorldPoses(
        static_transforms=load_static_transforms(
            session=session, recording_id=sequence.recording_id
        ),
        dynamic_transforms=dynamic_transforms,
    )
    world_frame_id = world.world_frame_of(ego_frame_id)
    if world_frame_id is None:
        return None
    return _EgoWorld(
        world=world,
        ego_frame_id=ego_frame_id,
        world_frame_id=world_frame_id,
        ego_timestamps_ns=sorted(
            edge.timestamp_ns for edge in dynamic_transforms if edge.child_frame_id == ego_frame_id
        ),
    )


def _ego_pose(tick: TickView, ego_world: _EgoWorld) -> EgoPose | None:
    timestamp_ns = tick.timestamp_ns
    if timestamp_ns is None:
        return None
    if not _has_edge_near(timestamps_ns=ego_world.ego_timestamps_ns, timestamp_ns=timestamp_ns):
        return None
    matrix = ego_world.world.lookup_transform(
        source_frame_id=ego_world.ego_frame_id,
        target_frame_id=ego_world.world_frame_id,
        timestamp_ns=timestamp_ns,
    )
    position, rotation = transforms.transform_pose(
        matrix=matrix, position=_ORIGIN, rotation=_IDENTITY_ROTATION
    )
    return EgoPose(timestamp_ns=timestamp_ns, position=position, rotation=rotation)


def _has_edge_near(timestamps_ns: Sequence[int], timestamp_ns: int) -> bool:
    """Return whether a sorted timestamp is within `DYNAMIC_TRANSFORM_WINDOW_NS` of a time."""
    after = bisect.bisect_left(timestamps_ns, timestamp_ns)
    neighbors = timestamps_ns[max(after - 1, 0) : after + 1]
    window_ns = calibration.DYNAMIC_TRANSFORM_WINDOW_NS
    return any(abs(neighbor - timestamp_ns) <= window_ns for neighbor in neighbors)
