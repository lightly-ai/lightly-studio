"""Build plain sample records from the database rows of samples."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.group import GroupTable
from lightly_studio.models.image import ImageTable
from lightly_studio.models.mcap import McapTable
from lightly_studio.models.sample_query import (
    GroupComponentResponse,
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    SampleInclude,
    SampleRecord,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.video import VideoFrameTable, VideoTable
from lightly_studio.resolvers import group_resolver, sample_resolver, video_resolver
from lightly_studio.resolvers.sample_resolver.get_rows_by_ids import SampleRow
from lightly_studio.services.sample_services import sample_query_service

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
    the result. An ID that is in `sample_ids` two times gives two records.

    Raises:
        ValueError: If the sample type has no records.
    """
    rows = sample_resolver.get_rows_by_ids(
        session=session, sample_type=sample_type, sample_ids=sample_ids
    )
    return to_records(session=session, rows=rows, include=include)


def get_group_component(
    session: Session, group_sample_id: UUID, key: str
) -> GroupComponentResponse:
    """Get the component of a group sample for a key, without included data.

    Raises:
        KeyError: If the key is not in the group schema.
        ValueError: If the component sample has no record of the component type.
    """
    component_id, component_type = group_resolver.get_group_component_with_type(
        session=session, sample_id=group_sample_id, key=key
    )
    if component_id is None:
        return GroupComponentResponse.model_validate(
            {"sample_type": component_type, "sample": None}
        )
    records = get_records(
        session=session, sample_type=component_type, sample_ids=[component_id], include=[]
    )
    if not records:
        raise ValueError(
            f"Sample with id '{component_id}' of type '{component_type.value}' does not exist."
        )
    return GroupComponentResponse.model_validate(
        {"sample_type": component_type, "sample": records[0]}
    )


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


def to_image_records(
    session: Session, rows: Sequence[ImageTable], include: Sequence[SampleInclude]
) -> list[ImageSampleRecord]:
    """Build the records of image rows, with the included data. See `to_records`."""
    records = to_records(session=session, rows=rows, include=include)
    return cast(list[ImageSampleRecord], records)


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
