"""Give all cuboids of an object track the dimensions of one of its cuboids."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.mcap_sequence_tracks import TrackDimensionsView
from lightly_studio.resolvers import evaluation_run_resolver
from lightly_studio.services.recording_service import track_cuboid_rows
from lightly_studio.services.recording_service.get_ticks import get_ticks


def apply_track_dimensions(  # noqa: PLR0913
    session: Session,
    dataset_id: UUID,
    sequence_id: UUID,
    track_id: UUID,
    source_annotation_id: UUID,
    annotation_source_id: UUID,
) -> TrackDimensionsView | None:
    """Give every cuboid of a track in one sequence and source the size of the source cuboid.

    Only the size changes. Each cuboid keeps its center, its rotation and its manual or
    interpolated state. Ticks without a cuboid stay empty.

    Args:
        session: The database session.
        dataset_id: The dataset the sequence must belong to.
        sequence_id: The sequence sample ID.
        track_id: The track to change.
        source_annotation_id: The cuboid whose size all cuboids of the track get.
        annotation_source_id: The annotation source holding the track's cuboids.

    Returns:
        All cuboids of the track before and after the change, or `None` if the sequence does
        not exist or does not belong to `dataset_id`.

    Raises:
        ValueError: If the source cuboid is not part of the track.
    """
    tick_list = get_ticks(session=session, dataset_id=dataset_id, sequence_id=sequence_id)
    if tick_list is None:
        return None
    rows = track_cuboid_rows.load_track_cuboid_rows(
        session=session,
        track_id=track_id,
        sequence_id=sequence_id,
        annotation_source_id=annotation_source_id,
        seq_numbers=[tick.seq_number for tick in tick_list.ticks],
    )
    source = next((row for row in rows if row.annotation.sample_id == source_annotation_id), None)
    if source is None:
        raise ValueError("The source cuboid is not part of the track in this sequence.")

    before = [track_cuboid_rows.snapshot_of(row=row) for row in rows]
    for row in rows:
        row.details.sx = source.details.sx
        row.details.sy = source.details.sy
        row.details.sz = source.details.sz
    after = [track_cuboid_rows.snapshot_of(row=row) for row in rows]
    changed_count = sum(1 for old, new in zip(before, after) if old != new)
    if changed_count > 0:
        try:
            # This also commits the new sizes.
            evaluation_run_resolver.mark_stale_by_collection_id(
                session=session, collection_id=annotation_source_id
            )
        except Exception:
            session.rollback()
            raise
    return TrackDimensionsView(changed_count=changed_count, before=before, after=after)
