"""Get the ticks of the manual cuboids of an object track in a sequence."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement
from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sequence import SampleSequenceLinkTable


def get_manual_cuboid_seq_numbers(
    session: Session, object_track_id: UUID, annotation_source_id: UUID, sequence_id: UUID
) -> list[int]:
    """Return the ticks of the track's manual cuboids of one source in a sequence, sorted."""
    return list(
        session.exec(
            select(col(SampleSequenceLinkTable.seq_number))
            .select_from(AnnotationBaseTable)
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
                col(Cuboid3DAnnotationTable.interpolated).is_(False),
            )
            .order_by(col(SampleSequenceLinkTable.seq_number))
        ).all()
    )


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
