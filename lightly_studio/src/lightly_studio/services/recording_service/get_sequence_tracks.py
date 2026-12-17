"""Sequence track read operations."""

from __future__ import annotations

import bisect
from collections.abc import Callable, Mapping, Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.core.mcap.errors import McapAccessError
from lightly_studio.core.mcap.reader import McapFileReader, calibration
from lightly_studio.core.mcap.type_definitions import StaticTransform
from lightly_studio.models.dynamic_transform import DynamicTransformCoverage
from lightly_studio.models.mcap_sequence_tracks import SequenceTrackListView
from lightly_studio.resolvers import (
    dynamic_transform_resolver,
    mcap_group_sequence_resolver,
    mcap_sequence_track_resolver,
    recording_resolver,
)
from lightly_studio.services.recording_service import (
    load_dynamic_transforms,
    load_static_transforms,
    reader_cache,
    transform_to_target_frame,
)
from lightly_studio.services.recording_service.get_ticks import get_ticks
from lightly_studio.services.recording_service.load_dynamic_transforms import (
    DynamicTransformsByTime,
)


def get_sequence_tracks(
    session: Session,
    dataset_id: UUID,
    sequence_id: UUID,
    annotation_source_id: UUID | None = None,
    target_frame_id: str | None = None,
) -> SequenceTrackListView | None:
    """Return cuboid tracks for a sequence, or None if it is outside the dataset.

    Args:
        session: The database session.
        dataset_id: The dataset the sequence must belong to.
        sequence_id: The sequence sample ID.
        annotation_source_id: Only return annotations from this annotation source.
        target_frame_id: The coordinate frame the scene is shown in. If a tick's cuboids
            cannot be mapped to this frame, the scene shows the sensor frames instead, so
            only that tick's cuboids stored in a sensor frame are kept. `None` keeps every
            annotation.

    Returns:
        The tracks with their annotations, or `None` if the sequence does not exist
        or does not belong to `dataset_id`.
    """
    tick_list = get_ticks(session=session, dataset_id=dataset_id, sequence_id=sequence_id)
    if tick_list is None:
        return None
    tracks = mcap_sequence_track_resolver.get_all(
        session=session,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        annotation_source_id=annotation_source_id,
    )
    if target_frame_id is None:
        return tracks

    frame_ids_by_seq_number: dict[int, set[str]] = {}
    for track in tracks.tracks:
        for annotation in track.annotations:
            frame_ids_by_seq_number.setdefault(annotation.seq_number, set()).add(
                annotation.frame_id
            )
    hidden_seq_numbers = _seq_numbers_outside_frame(
        session=session,
        sequence_id=sequence_id,
        timestamps_ns={tick.seq_number: tick.timestamp_ns for tick in tick_list.ticks},
        frame_ids_by_seq_number=frame_ids_by_seq_number,
        target_frame_id=target_frame_id,
    )
    if not hidden_seq_numbers:
        return tracks
    # At these ticks the scene falls back to the sensor frames, so only cuboids stored in a
    # sensor frame still show.
    sensor_frame_ids = _sensor_frame_ids(session=session, sequence_id=sequence_id)
    for track in tracks.tracks:
        track.annotations = [
            annotation
            for annotation in track.annotations
            if annotation.seq_number not in hidden_seq_numbers
            or annotation.frame_id in sensor_frame_ids
        ]
    return tracks


def _sensor_frame_ids(session: Session, sequence_id: UUID) -> set[str]:
    """Return the coordinate frames of the sequence's sensors."""
    try:
        info = mcap_group_sequence_resolver.get_info(session=session, sample_id=sequence_id)
    except ValueError:
        return set()
    if info is None:
        return set()
    return {component.frame_id for component in info.components if component.frame_id}


def _seq_numbers_outside_frame(
    session: Session,
    sequence_id: UUID,
    timestamps_ns: Mapping[int, int | None],
    frame_ids_by_seq_number: Mapping[int, set[str]],
    target_frame_id: str,
) -> set[int]:
    """Return the ticks whose cuboids cannot be mapped to the target frame.

    This matches the tick details: a tick whose cuboids cannot all be mapped shows
    none of them. The transforms are loaded once for all ticks.
    """
    source_frame_ids_by_seq_number = {
        seq_number: frame_ids - {target_frame_id}
        for seq_number, frame_ids in frame_ids_by_seq_number.items()
        if frame_ids - {target_frame_id}
    }
    if not source_frame_ids_by_seq_number:
        return set()

    hidden = {
        seq_number
        for seq_number in source_frame_ids_by_seq_number
        if timestamps_ns.get(seq_number) is None
    }
    timed = {
        seq_number: timestamp_ns
        for seq_number in source_frame_ids_by_seq_number
        if (timestamp_ns := timestamps_ns.get(seq_number)) is not None
    }
    if not timed:
        return hidden

    sequence = mcap_group_sequence_resolver.get_by_id(session=session, sample_id=sequence_id)
    recording = (
        None
        if sequence is None
        else recording_resolver.get_by_id(session=session, recording_id=sequence.recording_id)
    )
    if recording is None:
        return hidden | set(timed)

    static_transforms = load_static_transforms.load_static_transforms(
        session=session, recording_id=recording.recording_id
    )
    window_ns = calibration.DYNAMIC_TRANSFORM_WINDOW_NS
    dynamic_edge_frames_at = _dynamic_edge_frames_lookup(
        session=session,
        recording_id=recording.recording_id,
        start_ns=max(min(timed.values()) - window_ns, 0),
        end_ns=max(timed.values()) + window_ns,
    )
    with reader_cache.borrow_reader(uri=recording.uri) as reader:
        frame_mapping_check = _FrameMappingCheck(
            reader=reader,
            target_frame_id=target_frame_id,
            static_transforms=static_transforms,
        )
        for seq_number, timestamp_ns in timed.items():
            if not frame_mapping_check.can_map(
                source_frame_ids=source_frame_ids_by_seq_number[seq_number],
                timestamp_ns=timestamp_ns,
                dynamic_edge_frames=dynamic_edge_frames_at(timestamp_ns),
            ):
                hidden.add(seq_number)
    return hidden


# The (parent, child) frames of the dynamic edges at one capture time, in tree order.
_DynamicEdgeFrames = tuple[tuple[str, str], ...]

# Returns the frames of the dynamic edges at a capture time, or `None` if they come from
# the file.
_DynamicEdgeFramesAt = Callable[[int], _DynamicEdgeFrames | None]


class _FrameMappingCheck:
    """Checks whether chains of transforms connect source frames to a target frame.

    Whether a chain exists depends only on the frames of the edges, not on the edge
    poses. Most ticks of a sequence use the same frames, so the check builds one
    transform tree for each distinct set of frames and reuses the result.
    """

    def __init__(
        self,
        reader: McapFileReader,
        target_frame_id: str,
        static_transforms: Sequence[StaticTransform],
    ) -> None:
        self._reader = reader
        self._target_frame_id = target_frame_id
        self._static_transforms = static_transforms
        self._can_map_by_frames: dict[tuple[frozenset[str], _DynamicEdgeFrames], bool] = {}

    def can_map(
        self,
        source_frame_ids: set[str],
        timestamp_ns: int,
        dynamic_edge_frames: _DynamicEdgeFrames | None,
    ) -> bool:
        """Whether a chain of transforms connects every source frame to the target.

        Args:
            source_frame_ids: The frames to map from.
            timestamp_ns: The capture time of the tick.
            dynamic_edge_frames: The (parent, child) frames of the dynamic edges at
                `timestamp_ns`. `None` reads the dynamic edges from the file.
        """
        if dynamic_edge_frames is None:
            return self._can_map_uncached(
                source_frame_ids=source_frame_ids,
                timestamp_ns=timestamp_ns,
                dynamic_transforms=None,
            )
        key = (frozenset(source_frame_ids), dynamic_edge_frames)
        if key not in self._can_map_by_frames:
            self._can_map_by_frames[key] = self._can_map_uncached(
                source_frame_ids=source_frame_ids,
                timestamp_ns=timestamp_ns,
                dynamic_transforms=[
                    _edge_without_pose(
                        parent_frame_id=parent, child_frame_id=child, timestamp_ns=timestamp_ns
                    )
                    for parent, child in dynamic_edge_frames
                ],
            )
        return self._can_map_by_frames[key]

    def _can_map_uncached(
        self,
        source_frame_ids: set[str],
        timestamp_ns: int,
        dynamic_transforms: Sequence[StaticTransform] | None,
    ) -> bool:
        try:
            for source_frame_id in source_frame_ids:
                transform_to_target_frame.transform_to_target_frame(
                    reader=self._reader,
                    source_frame_id=source_frame_id,
                    target_frame_id=self._target_frame_id,
                    timestamp_ns=timestamp_ns,
                    static_transforms=self._static_transforms,
                    dynamic_transforms=dynamic_transforms,
                )
        except McapAccessError:
            return False
        return True


def _dynamic_edge_frames_lookup(
    session: Session, recording_id: UUID, start_ns: int, end_ns: int
) -> _DynamicEdgeFramesAt:
    """Return a lookup of the frames of the dynamic edges at the capture times of a range.

    The lookup reads a summary of the stored edges, not the edges themselves, because a
    sequence can have tens of thousands of them.
    """
    window_ns = calibration.DYNAMIC_TRANSFORM_WINDOW_NS
    coverages = dynamic_transform_resolver.get_coverage(
        session=session,
        recording_id=recording_id,
        start_ns=start_ns,
        end_ns=end_ns,
        max_gap_ns=2 * window_ns,
    )
    if not coverages:
        if dynamic_transform_resolver.has_any(session=session, recording_id=recording_id):
            return lambda _: ()
        return lambda _: None
    child_frame_ids = [coverage.child for coverage in coverages]
    if len(set(child_frame_ids)) < len(child_frame_ids):
        # A child frame with two parents uses the parent of its closest edge at each
        # capture time, which the summary does not show.
        return _closest_edge_frames_lookup(
            session=session, recording_id=recording_id, start_ns=start_ns, end_ns=end_ns
        )

    def covered_edge_frames(timestamp_ns: int) -> _DynamicEdgeFrames:
        return tuple(
            (coverage.parent, coverage.child)
            for coverage in coverages
            if _is_covered(coverage=coverage, timestamp_ns=timestamp_ns, window_ns=window_ns)
        )

    return covered_edge_frames


def _closest_edge_frames_lookup(
    session: Session, recording_id: UUID, start_ns: int, end_ns: int
) -> _DynamicEdgeFramesAt:
    """Return a lookup that reads the frames of the closest stored edges."""
    edges = load_dynamic_transforms.load_dynamic_transforms_between(
        session=session, recording_id=recording_id, start_ns=start_ns, end_ns=end_ns
    )
    edges_by_time = DynamicTransformsByTime(edges=edges or [])

    def closest_edge_frames(timestamp_ns: int) -> _DynamicEdgeFrames:
        closest = calibration.closest_dynamic_transforms(
            edges=edges_by_time.near(timestamp_ns=timestamp_ns), timestamp_ns=timestamp_ns
        )
        return tuple((edge.parent_frame_id, edge.child_frame_id) for edge in closest)

    return closest_edge_frames


def _is_covered(coverage: DynamicTransformCoverage, timestamp_ns: int, window_ns: int) -> bool:
    """Whether the edge has a capture time within `window_ns` of `timestamp_ns`."""
    if not (
        coverage.first_timestamp_ns - window_ns
        <= timestamp_ns
        <= coverage.last_timestamp_ns + window_ns
    ):
        return False
    # Only the last gap that starts before the window can contain the window, because
    # the gaps do not overlap.
    gap_index = bisect.bisect_left(coverage.gap_starts_ns, timestamp_ns - window_ns) - 1
    return gap_index < 0 or coverage.gap_ends_ns[gap_index] <= timestamp_ns + window_ns


def _edge_without_pose(
    parent_frame_id: str, child_frame_id: str, timestamp_ns: int
) -> StaticTransform:
    """Return an edge with the identity pose, for a check that uses only the frames."""
    return StaticTransform(
        parent_frame_id=parent_frame_id,
        child_frame_id=child_frame_id,
        translation=(0.0, 0.0, 0.0),
        rotation=(0.0, 0.0, 0.0, 1.0),
        timestamp_ns=timestamp_ns,
    )
