"""Get the ticks of the manual cuboids of an object track in a sequence."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers.annotation_resolver import track_cuboids_in_sequence


def get_manual_cuboid_seq_numbers(
    session: Session, object_track_id: UUID, annotation_source_id: UUID, sequence_id: UUID
) -> list[int]:
    """Return the ticks of the track's manual cuboids of one source in a sequence, sorted."""
    statement = track_cuboids_in_sequence.where_track_cuboids_in_sequence(
        statement=select(col(SampleSequenceLinkTable.seq_number)).select_from(AnnotationBaseTable),
        object_track_id=object_track_id,
        annotation_source_id=annotation_source_id,
        sequence_id=sequence_id,
    )
    return list(
        session.exec(
            statement.where(col(Cuboid3DAnnotationTable.interpolated).is_(False)).order_by(
                col(SampleSequenceLinkTable.seq_number)
            )
        ).all()
    )
