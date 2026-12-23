"""Get the cuboids of an object track on a span of ticks of a sequence."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.annotation.cuboid_interpolation import CuboidInterpolationRange
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers.annotation_resolver import track_cuboids_in_sequence


def get_track_cuboids_in_sequence(
    session: Session, object_track_id: UUID, seq_number_range: CuboidInterpolationRange
) -> list[tuple[AnnotationBaseTable, Cuboid3DAnnotationTable, int]]:
    """Return the track's cuboids of one source on the ticks of a span of a sequence.

    Args:
        session: The database session.
        object_track_id: The track of the cuboids.
        seq_number_range: The sequence, the annotation source and the inclusive span of
            ticks of the cuboids.

    Returns:
        The annotation, its cuboid and its tick number for each cuboid, sorted by tick
        and then by annotation ID.
    """
    statement = track_cuboids_in_sequence.where_track_cuboids_in_sequence(
        statement=select(
            AnnotationBaseTable,
            Cuboid3DAnnotationTable,
            col(SampleSequenceLinkTable.seq_number),
        ),
        object_track_id=object_track_id,
        annotation_source_id=seq_number_range.annotation_source_id,
        sequence_id=seq_number_range.sequence_id,
    )
    rows = session.exec(
        statement.where(
            col(SampleSequenceLinkTable.seq_number) >= seq_number_range.start_seq_number,
            col(SampleSequenceLinkTable.seq_number) <= seq_number_range.end_seq_number,
        ).order_by(
            col(SampleSequenceLinkTable.seq_number),
            col(AnnotationBaseTable.sample_id),
        )
    ).all()
    return [(annotation, cuboid, seq_number) for annotation, cuboid, seq_number in rows]
