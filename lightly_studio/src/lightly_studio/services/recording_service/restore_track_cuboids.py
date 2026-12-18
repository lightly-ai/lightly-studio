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

    A snapshot entry applies to the track's cuboid with the same annotation ID. Entries of a
    cuboid that is not in the track anymore are skipped, and no cuboid is created or deleted.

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
    rows_by_annotation_id = {
        row.annotation.sample_id: row
        for row in track_cuboid_rows.load_track_cuboid_rows(
            session=session,
            track_id=track_id,
            sequence_id=sequence_id,
            annotation_source_id=annotation_source_id,
            seq_numbers=[tick.seq_number for tick in tick_list.ticks],
        )
    }
    restored = 0
    try:
        for snapshot in cuboids:
            row = rows_by_annotation_id.get(snapshot.annotation_id)
            if row is None:
                continue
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
