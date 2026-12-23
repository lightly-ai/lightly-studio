"""Select the cuboids of an object track of one annotation source in a sequence."""

from __future__ import annotations

from typing import Any, TypeVar
from uuid import UUID

from sqlalchemy import Select
from sqlmodel import col

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sequence import SampleSequenceLinkTable

_SelectT = TypeVar("_SelectT", bound=Select[Any])


def where_track_cuboids_in_sequence(
    statement: _SelectT, object_track_id: UUID, annotation_source_id: UUID, sequence_id: UUID
) -> _SelectT:
    """Join the cuboid and tick tables and keep the track's cuboids of one source in a sequence.

    The statement must select from ``AnnotationBaseTable``. It can then select the columns
    of ``Cuboid3DAnnotationTable`` and ``SampleSequenceLinkTable``.
    """
    return (
        statement.join(
            Cuboid3DAnnotationTable,
            col(Cuboid3DAnnotationTable.sample_id) == col(AnnotationBaseTable.sample_id),
        )
        .join(
            SampleSequenceLinkTable,
            col(SampleSequenceLinkTable.sample_id) == col(AnnotationBaseTable.parent_sample_id),
        )
        .join(SampleTable, col(SampleTable.sample_id) == col(AnnotationBaseTable.sample_id))
        .where(
            col(AnnotationBaseTable.object_track_id) == object_track_id,
            col(AnnotationBaseTable.annotation_type) == AnnotationType.CUBOID_3D,
            col(SampleTable.collection_id) == annotation_source_id,
            col(SampleSequenceLinkTable.sequence_sample_id) == sequence_id,
        )
    )
