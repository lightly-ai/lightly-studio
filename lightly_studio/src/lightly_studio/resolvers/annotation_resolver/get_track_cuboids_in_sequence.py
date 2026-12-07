"""Get the cuboids of an object track on a span of ticks of a sequence."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement
from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sequence import SampleSequenceLinkTable


def get_track_cuboids_in_sequence(  # noqa: PLR0913
    session: Session,
    object_track_id: UUID,
    annotation_source_id: UUID,
    sequence_id: UUID,
    start_seq_number: int,
    end_seq_number: int,
) -> list[tuple[AnnotationBaseTable, Cuboid3DAnnotationTable, int]]:
    """Return the track's cuboids of one source on the ticks of a span of a sequence.

    Args:
        session: The database session.
        object_track_id: The track of the cuboids.
        annotation_source_id: The annotation source of the cuboids.
        sequence_id: The sequence sample ID.
        start_seq_number: The first tick of the span.
        end_seq_number: The last tick of the span.

    Returns:
        The annotation, its cuboid and its tick number for each cuboid, sorted by tick.
    """
    rows = session.exec(
        select(
            AnnotationBaseTable,
            Cuboid3DAnnotationTable,
            col(SampleSequenceLinkTable.seq_number),
        )
        .join(
            Cuboid3DAnnotationTable,
            col(Cuboid3DAnnotationTable.sample_id) == col(AnnotationBaseTable.sample_id),
        )
        .join(
            SampleSequenceLinkTable,
            col(SampleSequenceLinkTable.sample_id) == col(AnnotationBaseTable.parent_sample_id),
        )
        .join(SampleTable, col(SampleTable.sample_id) == col(AnnotationBaseTable.sample_id))
        .where(
            *_track_cuboids_in_sequence(
                object_track_id=object_track_id,
                annotation_source_id=annotation_source_id,
                sequence_id=sequence_id,
            ),
            col(SampleSequenceLinkTable.seq_number) >= start_seq_number,
            col(SampleSequenceLinkTable.seq_number) <= end_seq_number,
        )
        .order_by(
            col(SampleSequenceLinkTable.seq_number),
            col(AnnotationBaseTable.sample_id),
        )
    ).all()
    return [(annotation, cuboid, seq_number) for annotation, cuboid, seq_number in rows]


def _track_cuboids_in_sequence(
    object_track_id: UUID, annotation_source_id: UUID, sequence_id: UUID
) -> Sequence[ColumnElement[bool]]:
    """Return the conditions that select the track's cuboids of one source in a sequence."""
    return [
        col(AnnotationBaseTable.object_track_id) == object_track_id,
        col(AnnotationBaseTable.annotation_type) == AnnotationType.CUBOID_3D,
        col(SampleTable.collection_id) == annotation_source_id,
        col(SampleSequenceLinkTable.sequence_sample_id) == sequence_id,
    ]
