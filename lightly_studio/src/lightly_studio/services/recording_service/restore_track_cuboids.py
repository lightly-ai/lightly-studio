"""Write a snapshot of a track's cuboids back to the database."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.resolvers import evaluation_run_resolver
from lightly_studio.services.recording_service import track_cuboid_rows
from lightly_studio.services.recording_service.get_ticks import get_ticks


def restore_track_cuboids(  # noqa: PLR0913
    session: Session,
    dataset_id: UUID,
    sequence_id: UUID,
    track_id: UUID,
    annotation_source_id: UUID,
    cuboids: Sequence[TrackCuboidSnapshot],
) -> int | None:
    """Set the geometry and the interpolated flag of the track's cuboids from a snapshot.

    A snapshot entry applies to the track's cuboid with the same annotation ID. If that cuboid
    is gone, the entry applies to the only other unmatched cuboid on its tick, when the tick has
    exactly one unmatched entry and one unmatched cuboid. Other entries are skipped, and no
    cuboid is created or deleted.

    Args:
        session: The database session.
        dataset_id: The dataset the sequence must belong to.
        sequence_id: The sequence sample ID.
        track_id: The track of the cuboids.
        annotation_source_id: The annotation source holding the track's cuboids.
        cuboids: The cuboids to write.

    Returns:
        The number of restored cuboids, or `None` if the sequence does not exist or does not
        belong to `dataset_id`.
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
    restored = 0
    try:
        for snapshot, row in _pair_snapshots_with_rows(cuboids=cuboids, rows=rows):
            track_cuboid_rows.write_cuboid(
                session=session, details=row.details, cuboid=snapshot.cuboid
            )
            restored += 1
        if restored > 0:
            # This also commits the restored cuboids.
            evaluation_run_resolver.mark_stale_by_collection_id(
                session=session, collection_id=annotation_source_id
            )
    except Exception:
        session.rollback()
        raise
    return restored


def _pair_snapshots_with_rows(
    cuboids: Sequence[TrackCuboidSnapshot],
    rows: Sequence[track_cuboid_rows.TrackCuboidRow],
) -> list[tuple[TrackCuboidSnapshot, track_cuboid_rows.TrackCuboidRow]]:
    """Return the snapshot entries that have a cuboid to restore, each with its cuboid.

    Entries match by annotation ID. An entry whose cuboid was deleted and recreated, for
    example by interpolation, matches the one unmatched cuboid on its tick, if that tick has
    exactly one unmatched entry.
    """
    rows_by_annotation_id = {row.annotation.sample_id: row for row in rows}
    pairs = [
        (snapshot, rows_by_annotation_id[snapshot.annotation_id])
        for snapshot in cuboids
        if snapshot.annotation_id in rows_by_annotation_id
    ]
    matched_ids = {row.annotation.sample_id for _, row in pairs}
    unmatched_snapshots = [
        snapshot for snapshot in cuboids if snapshot.annotation_id not in rows_by_annotation_id
    ]
    unmatched_rows = [row for row in rows if row.annotation.sample_id not in matched_ids]
    for seq_number in {snapshot.seq_number for snapshot in unmatched_snapshots}:
        tick_snapshots = [s for s in unmatched_snapshots if s.seq_number == seq_number]
        tick_rows = [row for row in unmatched_rows if row.seq_number == seq_number]
        if len(tick_snapshots) == 1 and len(tick_rows) == 1:
            pairs.append((tick_snapshots[0], tick_rows[0]))
    return pairs
