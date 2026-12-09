"""Implementation of the update_fields resolver function."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import update
from sqlmodel import Session, col

from lightly_studio.models.collection import SampleType
from lightly_studio.models.image import ImageTable
from lightly_studio.models.mcap import McapTable
from lightly_studio.models.video import VideoFrameTable, VideoTable

_TABLES_BY_SAMPLE_TYPE: dict[
    SampleType, type[ImageTable] | type[VideoTable] | type[VideoFrameTable] | type[McapTable]
] = {
    SampleType.IMAGE: ImageTable,
    SampleType.VIDEO: VideoTable,
    SampleType.VIDEO_FRAME: VideoFrameTable,
    SampleType.MCAP: McapTable,
}


def update_fields(
    session: Session,
    sample_type: SampleType,
    sample_fields: Sequence[tuple[UUID, Mapping[str, Any]]],
) -> None:
    """Set fields of samples of one sample type, for example the width of images.

    Args:
        session: The database session.
        sample_type: The type of the samples.
        sample_fields: Pairs of a sample ID and the new field values, for example
            `{"width": 640}`. The keys are field names of the table of the sample type.

    Raises:
        ValueError: If samples of the type have no fields to set.
    """
    table = _TABLES_BY_SAMPLE_TYPE.get(sample_type)
    if table is None:
        raise ValueError(f"Samples of type '{sample_type.value}' have no fields to set.")
    # TODO(Iunir, 11/2026): Accept only the field names of the samples before an HTTP route uses it.
    for sample_id, fields in sample_fields:
        session.execute(
            update(table)
            .where(col(table.sample_id) == sample_id)
            .values(**fields)
            # A session sync scans all loaded rows for each sample. The caller sets the rows.
            .execution_options(synchronize_session=False)
        )
    session.commit()
