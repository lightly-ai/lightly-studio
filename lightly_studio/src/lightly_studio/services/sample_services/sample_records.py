"""Build plain sample records from the database rows of samples."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.collection import SampleType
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
from lightly_studio.resolvers import sample_resolver, video_resolver
from lightly_studio.services.sample_services import sample_query_service

SampleRow = ImageTable | VideoTable | VideoFrameTable | GroupTable | McapTable

_TABLES: dict[SampleType, type[SampleRow]] = {
    SampleType.IMAGE: ImageTable,
    SampleType.VIDEO: VideoTable,
    SampleType.VIDEO_FRAME: VideoFrameTable,
    SampleType.GROUP: GroupTable,
    SampleType.MCAP: McapTable,
}
_RECORD_TYPES: dict[type[SampleRow], type[SampleRecord]] = {
    ImageTable: ImageSampleRecord,
    VideoTable: VideoSampleRecord,
    VideoFrameTable: VideoFrameSampleRecord,
    GroupTable: GroupSampleRecord,
    McapTable: McapSampleRecord,
}


def get_records(
    session: Session,
    sample_type: SampleType,
    sample_ids: Sequence[UUID],
    include: Sequence[SampleInclude],
) -> list[SampleRecord]:
    """Get the records of samples of one type by ID, with the included data.

    The records are in the order of `sample_ids`. IDs without a sample of the type are not in
    the result.

    Raises:
        ValueError: If the sample type has no records.
    """
    table = _TABLES.get(sample_type)
    if table is None:
        raise ValueError(f"Samples of type {sample_type.value} have no records.")
    rows = _get_rows(session=session, table=table, sample_ids=sample_ids)
    return to_records(session=session, rows=rows, include=include)


def to_records(
    session: Session, rows: Sequence[SampleRow], include: Sequence[SampleInclude]
) -> list[SampleRecord]:
    """Build the records of sample rows, with the included data.

    Loads the samples, the parent videos of video frames and each included data with one query
    for each batch of rows, not one query for each row.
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


def _parent_videos(session: Session, rows: Sequence[SampleRow]) -> dict[UUID, SampleRecord]:
    """Get the records of the parent videos of the video frames in `rows`, by video ID."""
    video_ids = list(
        dict.fromkeys(row.parent_sample_id for row in rows if isinstance(row, VideoFrameTable))
    )
    if not video_ids:
        return {}
    videos = video_resolver.get_many_by_id(session=session, sample_ids=video_ids)
    records = to_records(session=session, rows=videos, include=[])
    return {record.sample_id: record for record in records}
