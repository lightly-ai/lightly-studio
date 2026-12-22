"""Write a snapshot of a track's cuboids back to the database."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.resolvers import evaluation_run_resolver
from lightly_studio.services.recording_service import track_cuboid_rows
from lightly_studio.services.recording_service.get_ticks import get_ticks
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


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
    is gone, an interpolated entry applies to the interpolated cuboid on its tick, when the
    tick has exactly one unmatched entry and one unmatched cuboid. Other entries are skipped,
    and no cuboid is created or deleted.

    The update runs as one write block, see `recorder.record_writes`.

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
    pairs = _pair_snapshots_with_rows(cuboids=cuboids, rows=rows)
    if not pairs:
        return 0
    try:
        with recorder.record_writes(
            session=session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
        ) as writes:
            writes.will_change(
                entity_type=EntityType.ANNOTATION,
                entity_ids=[row.annotation.sample_id for _, row in pairs],
            )
            for snapshot, row in pairs:
                track_cuboid_rows.write_cuboid(
                    session=session, details=row.details, cuboid=snapshot.cuboid
                )
            # This also commits the restored cuboids.
            evaluation_run_resolver.mark_stale_by_collection_id(
                session=session, collection_id=annotation_source_id
            )
    except Exception:
        session.rollback()
        raise
    return len(pairs)


def _pair_snapshots_with_rows(
    cuboids: Sequence[TrackCuboidSnapshot],
    rows: Sequence[track_cuboid_rows.TrackCuboidRow],
) -> list[tuple[TrackCuboidSnapshot, track_cuboid_rows.TrackCuboidRow]]:
    """Return the snapshot entries that have a cuboid to restore, each with its cuboid.

    Entries match by annotation ID. Of several entries with one annotation ID, the last one
    applies. The entries without a cuboid of their ID go to `_pair_recreated_cuboids`.
    """
    snapshots = list({snapshot.annotation_id: snapshot for snapshot in cuboids}.values())
    rows_by_annotation_id = {row.annotation.sample_id: row for row in rows}
    pairs = [
        (snapshot, rows_by_annotation_id[snapshot.annotation_id])
        for snapshot in snapshots
        if snapshot.annotation_id in rows_by_annotation_id
    ]
    matched_ids = {snapshot.annotation_id for snapshot, _ in pairs}
    pairs.extend(
        _pair_recreated_cuboids(
            snapshots=[s for s in snapshots if s.annotation_id not in matched_ids],
            rows=[row for row in rows if row.annotation.sample_id not in matched_ids],
        )
    )
    return pairs


def _pair_recreated_cuboids(
    snapshots: Sequence[TrackCuboidSnapshot],
    rows: Sequence[track_cuboid_rows.TrackCuboidRow],
) -> list[tuple[TrackCuboidSnapshot, track_cuboid_rows.TrackCuboidRow]]:
    """Pair unmatched entries and cuboids on the same tick.

    Interpolation deletes interpolated cuboids and creates them again with new IDs. A tick
    pairs its entry and its cuboid only if it has exactly one of each and both are interpolated,
    so a manual cuboid never gets the geometry of another cuboid.
    """
    snapshots_by_tick: dict[int, list[TrackCuboidSnapshot]] = defaultdict(list)
    for snapshot in snapshots:
        snapshots_by_tick[snapshot.seq_number].append(snapshot)
    rows_by_tick: dict[int, list[track_cuboid_rows.TrackCuboidRow]] = defaultdict(list)
    for row in rows:
        rows_by_tick[row.seq_number].append(row)
    pairs = []
    for seq_number, tick_snapshots in snapshots_by_tick.items():
        tick_rows = rows_by_tick.get(seq_number, [])
        if len(tick_snapshots) != 1 or len(tick_rows) != 1:
            continue
        snapshot, row = tick_snapshots[0], tick_rows[0]
        if snapshot.cuboid.interpolated and row.details.interpolated:
            pairs.append((snapshot, row))
    return pairs
