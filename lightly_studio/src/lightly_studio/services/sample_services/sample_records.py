"""Build plain sample records from the database rows of samples."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.group import GroupTable
from lightly_studio.models.image import ImageTable
from lightly_studio.models.mcap import McapTable
from lightly_studio.models.sample_query import (
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    SampleInclude,
    SampleRecord,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.video import VideoFrameTable, VideoTable
from lightly_studio.resolvers import sample_resolver
from lightly_studio.services.sample_services import sample_query_service
from lightly_studio.utils import batching

SampleRow = ImageTable | VideoTable | VideoFrameTable | GroupTable | McapTable

_RECORD_TYPES: dict[type[SampleRow], type[SampleRecord]] = {
    ImageTable: ImageSampleRecord,
    VideoTable: VideoSampleRecord,
    VideoFrameTable: VideoFrameSampleRecord,
    GroupTable: GroupSampleRecord,
    McapTable: McapSampleRecord,
}


def to_records(
    session: Session, rows: Sequence[SampleRow], include: Sequence[SampleInclude]
) -> list[SampleRecord]:
    """Build the records of sample rows, with the included data.

    Loads the samples, the parent videos of video frames and each included data with one query
    for all rows.
    """
    sample_ids = [row.sample_id for row in rows]
    samples = sample_resolver.get_many_by_id(session=session, sample_ids=sample_ids)
    sample_fields: dict[UUID, dict[str, Any]] = {
        sample.sample_id: sample.model_dump(include={"collection_id", "created_at", "updated_at"})
        for sample in samples
    }
    included = sample_query_service.get_included_fields(
        session=session, sample_ids=sample_ids, include=include
    )
    videos = _parent_videos(session=session, rows=rows)
    records = []
    for row in rows:
        # The row fields come last, so that its own creation times replace those of the sample.
        fields = {**sample_fields[row.sample_id], **row.model_dump(), **included[row.sample_id]}
        if isinstance(row, VideoFrameTable):
            fields["video"] = videos[row.parent_sample_id]
        records.append(_RECORD_TYPES[type(row)].model_validate(fields))
    return records


def _get_rows(
    session: Session, table: type[SampleRow], sample_ids: Sequence[UUID]
) -> list[SampleRow]:
    """Get the rows of a table by sample ID, in the order of `sample_ids`."""
    rows_by_id: dict[UUID, SampleRow] = {}
    for batch in batching.batched(items=sample_ids):
        statement = select(table).where(col(table.sample_id).in_(batch))
        # The type of `select` on a union of tables is `SQLModel`.
        rows = cast(Sequence[SampleRow], session.exec(statement).all())
        rows_by_id.update({row.sample_id: row for row in rows})
    return [rows_by_id[sample_id] for sample_id in sample_ids if sample_id in rows_by_id]


def _parent_videos(session: Session, rows: Sequence[SampleRow]) -> dict[UUID, SampleRecord]:
    """Get the records of the parent videos of the video frames in `rows`, by video ID."""
    video_ids = list(
        dict.fromkeys(row.parent_sample_id for row in rows if isinstance(row, VideoFrameTable))
    )
    if not video_ids:
        return {}
    videos = _get_rows(session=session, table=VideoTable, sample_ids=video_ids)
    records = to_records(session=session, rows=videos, include=[])
    return {record.sample_id: record for record in records}
