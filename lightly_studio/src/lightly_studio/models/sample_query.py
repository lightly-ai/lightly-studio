"""Request and response models of the v1 sample routes that the Python client uses."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal, Self, TypeAlias
from uuid import UUID

import pydantic
from pydantic import BaseModel

from lightly_studio.metadata import complex_metadata
from lightly_studio.models.annotation.annotation_base import AnnotationView
from lightly_studio.models.caption import CaptionView
from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import FieldRef, QueryExpr
from lightly_studio.models.sort_direction import SortDirection
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST

DEFAULT_PAGE_SIZE = 256
MAX_PAGE_SIZE = 1000


class SampleInclude(str, Enum):
    """Related data that the sample query returns with each sample."""

    TAGS = "tags"
    METADATA = "metadata"
    CAPTIONS = "captions"
    ANNOTATIONS = "annotations"


class SortKey(BaseModel):
    """One key of the sort order, on a field.

    Attributes:
        field: The field to sort by.
        direction: The sort direction.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    field: FieldRef
    direction: SortDirection = SortDirection.asc


class EvaluationMetricSortKey(BaseModel):
    """One key of the sort order, on a sample metric of an evaluation run.

    Attributes:
        run_name: The name of the evaluation run.
        metric_name: The name of the metric to sort by.
        direction: The sort direction.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    run_name: str
    metric_name: str
    direction: SortDirection = SortDirection.asc


class SampleQueryRequest(BaseModel):
    """Filter, sort and page of a sample query.

    Attributes:
        query_expr: The filter. None matches all samples of the collection.
        sort: The sort keys. Empty sorts video frames by video path and frame number, and other
            samples by creation time. The sample ID always breaks ties.
        cursor: The `next_cursor` of the previous page. None gets the first page.
        limit: The maximum number of samples in the page.
        offset: The number of samples to skip on the first page.
        include: The related data to return with each sample.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    query_expr: QueryExpr | None = None
    sort: list[SortKey | EvaluationMetricSortKey] = []
    cursor: str | None = None
    limit: int = pydantic.Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)
    offset: int = pydantic.Field(default=0, ge=0)
    include: list[SampleInclude] = []

    @pydantic.model_validator(mode="after")
    def validate_offset(self) -> Self:  # noqa: N804
        """Reject an offset together with a cursor."""
        if self.cursor is not None and self.offset > 0:
            raise ValueError("Use offset only on the first page, without a cursor.")
        return self


class EmbeddingQueryBody(BaseModel):
    """The body of a request to get the embeddings of the matching samples of a collection.

    Attributes:
        request: The filter, the sort and the offset of the samples. The `cursor` and the
            `limit` of the request are not used.
        limit: The maximum number of matching samples. None uses all.
        embedding_model_name: The embedding model. None uses the default model.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    request: SampleQueryRequest
    limit: int | None = pydantic.Field(default=None, ge=0)
    embedding_model_name: str | None = None


class MetadataQueryBody(BaseModel):
    """The body of a request to get the metadata of the matching samples of a collection.

    Attributes:
        request: The filter, the sort and the offset of the samples. The `cursor`, the `limit`
            and the `include` of the request are not used.
        limit: The maximum number of matching samples. None uses all.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    request: SampleQueryRequest
    limit: int | None = pydantic.Field(default=None, ge=0)


class MetadataRecord(BaseModel):
    """The metadata of a sample, as stored in JSON.

    Attributes:
        data: The metadata values. A value of a complex type, for example a GPS coordinate, is
            in its JSON form.
        metadata_schema: The type name of each metadata key, for example `"gps_coordinate"`.
    """

    data: dict[str, Any] = {}
    metadata_schema: dict[str, str] = {}

    def to_values(self) -> dict[str, Any]:
        """Get the metadata values, with objects for the values of a complex type."""
        return {
            key: complex_metadata.deserialize_complex_metadata(
                value=value, expected_type=self.metadata_schema.get(key, "")
            )
            for key, value in self.data.items()
        }


class MetadataRecordInput(MetadataRecord):
    """The metadata of a sample in a request.

    `MetadataRecord` is also in responses, where a client ignores unknown fields.
    """

    model_config = pydantic.ConfigDict(extra="forbid")


class MetadataBatchGetRequest(BaseModel):
    """The samples to get the metadata of.

    Attributes:
        sample_ids: The IDs of the samples.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    sample_ids: list[UUID] = pydantic.Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)


class MetadataBatchGetResponse(BaseModel):
    """The metadata of samples.

    Attributes:
        metadata: The metadata of each sample. A sample without a metadata row is not in it.
    """

    metadata: dict[UUID, MetadataRecord]


class SampleMetadataUpdate(BaseModel):
    """The new metadata of a sample.

    Attributes:
        sample_id: The ID of the sample.
        metadata: The metadata to merge into the metadata of the sample.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    sample_id: UUID
    metadata: MetadataRecordInput


class MetadataUpdateRequest(BaseModel):
    """The new metadata of samples.

    Attributes:
        samples: The new metadata of each sample.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    samples: list[SampleMetadataUpdate] = pydantic.Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)


class SampleFieldsUpdate(BaseModel):
    """The new field values of a sample.

    Attributes:
        sample_id: The ID of the sample.
        fields: The new value of each field, for example `{"width": 640}`.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    sample_id: UUID
    fields: dict[str, Any] = pydantic.Field(min_length=1)


class SampleFieldsUpdateRequest(BaseModel):
    """The new field values of samples of one sample type.

    Attributes:
        sample_type: The type of the samples.
        samples: The new field values of each sample.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    sample_type: SampleType
    samples: list[SampleFieldsUpdate] = pydantic.Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)


class SampleRecord(BaseModel):
    """The fields of a sample, without a database session.

    Attributes:
        sample_id: The ID of the sample.
        collection_id: The ID of the collection of the sample.
        created_at: The creation time of the sample.
        updated_at: The time of the last change of the sample.
        tags: The sorted tag names. None if the query did not include tags.
        metadata: The metadata. None if the query did not include metadata.
        captions: The captions. None if the query did not include captions.
        annotations: The annotations. None if the query did not include annotations.
    """

    sample_id: UUID
    collection_id: UUID
    created_at: datetime
    updated_at: datetime
    tags: list[str] | None = None
    metadata: MetadataRecord | None = None
    captions: list[CaptionView] | None = None
    annotations: list[AnnotationView] | None = None


class ImageSampleRecord(SampleRecord):
    """The fields of an image sample, without a database session.

    Attributes:
        file_name: The file name of the image.
        file_path_abs: The absolute path of the image file.
        width: The image width in pixels.
        height: The image height in pixels.
    """

    file_name: str
    file_path_abs: str
    width: int
    height: int


class VideoSampleRecord(SampleRecord):
    """The fields of a video sample, without a database session.

    Attributes:
        file_name: The file name of the video.
        file_path_abs: The absolute path of the video file.
        width: The video width in pixels.
        height: The video height in pixels.
        duration_s: The video duration in seconds. None if it is not known.
        fps: The frames per second of the video.
    """

    file_name: str
    file_path_abs: str
    width: int
    height: int
    duration_s: float | None = None
    fps: float


class VideoFrameSampleRecord(SampleRecord):
    """The fields of a video frame sample, without a database session.

    Attributes:
        frame_number: The frame number in the parent video.
        frame_timestamp_s: The presentation timestamp of the frame in seconds.
        frame_timestamp_pts: The presentation timestamp in the time base of the video.
        rotation_deg: The rotation of the encoded frame in degrees: 0, 90, 180 or 270.
        video: The parent video, without included data.
    """

    frame_number: int
    frame_timestamp_s: float
    frame_timestamp_pts: int
    rotation_deg: int
    video: VideoSampleRecord


class GroupSampleRecord(SampleRecord):
    """The fields of a group sample, without a database session."""


class McapSampleRecord(SampleRecord):
    """The fields of an MCAP sample, without a database session.

    Attributes:
        channel_id: The MCAP channel ID, unique in the source file.
        log_time_ns: The MCAP log time in nanoseconds.
        capture_timestamp_ns: The capture time of the sensor in nanoseconds.
        keyframe_log_time_ns: The log time of the keyframe to seek to before decoding. None if
            the channel has no keyframes.
    """

    channel_id: int
    log_time_ns: int
    capture_timestamp_ns: int
    keyframe_log_time_ns: int | None = None


AnySampleRecord: TypeAlias = (
    ImageSampleRecord
    | VideoSampleRecord
    | VideoFrameSampleRecord
    | GroupSampleRecord
    | McapSampleRecord
)
"""The record of a sample of any sample type that has records."""

RecordSampleType: TypeAlias = Literal[
    SampleType.IMAGE, SampleType.VIDEO, SampleType.VIDEO_FRAME, SampleType.GROUP, SampleType.MCAP
]
"""A sample type that has records."""


class SamplePage(BaseModel):
    """One page of a sample query.

    Attributes:
        sample_type: The sample type of the collection. It gives the record class of `samples`.
        samples: The samples of the page.
        next_cursor: The cursor of the next page. None on the last page.
    """

    sample_type: RecordSampleType
    samples: list[AnySampleRecord]
    next_cursor: str | None = None


class SampleBatchGetRequest(BaseModel):
    """The samples of one sample type to get by ID.

    Attributes:
        sample_type: The type of the samples. Only the sample types that have records are valid.
        sample_ids: The IDs of the samples.
        include: The related data to return with each sample.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    sample_type: RecordSampleType
    sample_ids: list[UUID] = pydantic.Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)
    include: list[SampleInclude] = []


class SampleBatchGetResponse(BaseModel):
    """The samples of a batch get by ID.

    Attributes:
        samples: The samples in the order of `sample_ids`. An ID that is two times in
            `sample_ids` gives two samples. IDs without a sample of the type are not in the
            result.
    """

    samples: list[AnySampleRecord]


class GroupComponentResponse(BaseModel):
    """The component of a group sample for one key.

    Attributes:
        sample_type: The sample type of the component. It gives the record class of `sample`.
            It can be a type without records if `sample` is None.
        sample: The component sample, without included data. None if the group has no sample
            for the key.
    """

    sample_type: SampleType
    sample: AnySampleRecord | None


class SampleLookupRequest(BaseModel):
    """The image file paths to look up in a collection.

    Attributes:
        file_paths: Absolute, normalized file paths. The lookup compares them exactly to the
            stored image paths.
    """

    model_config = pydantic.ConfigDict(extra="forbid")

    file_paths: list[str] = pydantic.Field(max_length=MAX_SAMPLE_IDS_PER_REQUEST)


class SampleLookupResponse(BaseModel):
    """The sample IDs of a lookup by a key, for example a file path or a file name stem.

    Attributes:
        sample_ids: The sample ID for each key that has a sample. A key without a sample is not
            in the result.
    """

    sample_ids: dict[str, UUID]
