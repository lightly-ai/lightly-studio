"""Track quality read operations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.core.mcap.errors import TransformNotFoundError
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.mcap_sequence_tracks import SequenceTrackView
from lightly_studio.models.track_quality import TrackQualityListView, TrackQualityView
from lightly_studio.resolvers import annotation_resolver, mcap_sequence_track_resolver
from lightly_studio.services.object_track_service import (
    track_quality_values,
    track_quality_warnings,
)
from lightly_studio.services.object_track_service.track_quality_values import QualityCuboid
from lightly_studio.services.recording_service import world_poses
from lightly_studio.services.recording_service.get_ticks import get_ticks
from lightly_studio.services.recording_service.world_poses import Pose, WorldPoses


def get_track_quality(
    session: Session,
    dataset_id: UUID,
    sequence_id: UUID,
    annotation_source_id: UUID | None = None,
) -> TrackQualityListView | None:
    """Return the quality of the cuboid tracks of a sequence, or None if it is outside the dataset.

    The values compare the stored cuboids of a track. With stored transforms, they are
    computed in the world frame, so a sensor frame that moves does not change them.

    Args:
        session: The database session.
        dataset_id: The dataset the sequence must belong to.
        sequence_id: The sequence sample ID.
        annotation_source_id: Only return tracks from this annotation source.

    Returns:
        One entry for each track and annotation source, in the order of the sequence
        tracks, or `None` if the sequence does not exist or does not belong to `dataset_id`.
    """
    tick_list = get_ticks(session=session, dataset_id=dataset_id, sequence_id=sequence_id)
    if tick_list is None:
        return None
    tracks = mcap_sequence_track_resolver.get_all(
        session=session,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        annotation_source_id=annotation_source_id,
    ).tracks
    timestamps_ns = {tick.seq_number: tick.timestamp_ns for tick in tick_list.ticks}
    cuboids_by_annotation_id = {
        annotation.sample_id: annotation
        for annotation in annotation_resolver.get_cuboids_by_object_track_ids(
            session=session, object_track_ids=[track.object_track_id for track in tracks]
        )
    }
    world = _load_world(session=session, sequence_id=sequence_id, timestamps_ns=timestamps_ns)
    return TrackQualityListView(
        tracks=[
            _track_quality(
                track=track,
                timestamps_ns=timestamps_ns,
                cuboids_by_annotation_id=cuboids_by_annotation_id,
                world=world,
            )
            for track in tracks
        ]
    )


def _load_world(
    session: Session, sequence_id: UUID, timestamps_ns: Mapping[int, int | None]
) -> WorldPoses | None:
    timestamps = [timestamp for timestamp in timestamps_ns.values() if timestamp is not None]
    if not timestamps:
        return None
    return world_poses.load_world_poses(
        session=session,
        sequence_id=sequence_id,
        start_ns=min(timestamps),
        end_ns=max(timestamps),
    )


def _track_quality(
    track: SequenceTrackView,
    timestamps_ns: Mapping[int, int | None],
    cuboids_by_annotation_id: Mapping[UUID, AnnotationBaseTable],
    world: WorldPoses | None,
) -> TrackQualityView:
    stored = sorted(
        (a for a in track.annotations if not a.interpolated), key=lambda a: a.seq_number
    )
    stored_cuboids: list[QualityCuboid] = []
    frame_ids: list[str] = []
    for annotation in stored:
        details = _details(cuboids_by_annotation_id, annotation.annotation_id)
        if details is None:
            continue
        stored_cuboids.append(
            QualityCuboid(
                seq_number=annotation.seq_number,
                annotation_id=annotation.annotation_id,
                timestamp_ns=timestamps_ns.get(annotation.seq_number),
                center=(details.px, details.py, details.pz),
                size=(details.sx, details.sy, details.sz),
                rotation=(details.qx, details.qy, details.qz, details.qw),
            )
        )
        frame_ids.append(annotation.frame_id)
    world_cuboids = (
        None
        if world is None or not stored_cuboids
        else _to_world(cuboids=stored_cuboids, frame_ids=frame_ids, world=world)
    )
    values = track_quality_values.compute_values(world_cuboids or stored_cuboids)
    return TrackQualityView(
        object_track_id=track.object_track_id,
        annotation_source_id=track.annotation_source_id,
        in_world_frame=world_cuboids is not None,
        values=values,
        warnings=track_quality_warnings.find_warnings(
            values=values,
            covered_seq_numbers=[annotation.seq_number for annotation in track.annotations],
        ),
    )


def _details(
    cuboids_by_annotation_id: Mapping[UUID, AnnotationBaseTable], annotation_id: UUID
) -> Cuboid3DAnnotationTable | None:
    annotation = cuboids_by_annotation_id.get(annotation_id)
    return None if annotation is None else annotation.cuboid_3d_details


def _to_world(
    cuboids: Sequence[QualityCuboid], frame_ids: Sequence[str], world: WorldPoses
) -> list[QualityCuboid] | None:
    """Map the cuboids to the world frame of the first one, or None if that is not possible."""
    world_frame_id = world.world_frame_of(frame_ids[0])
    if world_frame_id is None:
        return None
    mapped = []
    for cuboid, frame_id in zip(cuboids, frame_ids):
        if cuboid.timestamp_ns is None:
            return None
        try:
            pose = world.map_pose(
                pose=Pose(position=cuboid.center, rotation=cuboid.rotation),
                source_frame_id=frame_id,
                target_frame_id=world_frame_id,
                timestamp_ns=cuboid.timestamp_ns,
            )
        except TransformNotFoundError:
            return None
        mapped.append(
            QualityCuboid(
                seq_number=cuboid.seq_number,
                annotation_id=cuboid.annotation_id,
                timestamp_ns=cuboid.timestamp_ns,
                center=pose.position,
                size=cuboid.size,
                rotation=pose.rotation,
            )
        )
    return mapped
