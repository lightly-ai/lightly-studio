"""Implementation of the get_rows_by_ids resolver function."""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.collection import SampleType
from lightly_studio.models.group import GroupTable
from lightly_studio.models.image import ImageTable
from lightly_studio.models.mcap import McapTable
from lightly_studio.models.video import VideoFrameTable, VideoTable
from lightly_studio.utils import batching

SampleRow = ImageTable | VideoTable | VideoFrameTable | GroupTable | McapTable

_TABLES_BY_SAMPLE_TYPE: dict[SampleType, type[SampleRow]] = {
    SampleType.IMAGE: ImageTable,
    SampleType.VIDEO: VideoTable,
    SampleType.VIDEO_FRAME: VideoFrameTable,
    SampleType.GROUP: GroupTable,
    SampleType.MCAP: McapTable,
}


def get_rows_by_ids(
    session: Session, sample_type: SampleType, sample_ids: Sequence[UUID]
) -> list[SampleRow]:
    """Get the rows of samples of one sample type by ID, for example the image rows.

    The rows are in the order of `sample_ids`. IDs without a sample of the type are not in the
    result. An ID that is in `sample_ids` two times gives two rows.

    Raises:
        ValueError: If the sample type has no table of sample rows.
    """
    table = _TABLES_BY_SAMPLE_TYPE.get(sample_type)
    if table is None:
        raise ValueError(f"Samples of type '{sample_type.value}' have no rows.")
    rows_by_id: dict[UUID, SampleRow] = {}
    for batch in batching.batched(items=sample_ids):
        statement = select(table).where(col(table.sample_id).in_(batch))
        # The type of `select` on a union of tables is `SQLModel`.
        rows = cast(Sequence[SampleRow], session.exec(statement).all())
        rows_by_id.update({row.sample_id: row for row in rows})
    return [rows_by_id[sample_id] for sample_id in sample_ids if sample_id in rows_by_id]
