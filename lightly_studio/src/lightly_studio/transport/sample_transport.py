"""Transport protocol for samples."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_sequence import McapSequenceRecordingView
from lightly_studio.models.recording import RecordingView
from lightly_studio.models.sample_query import (
    SampleInclude,
    SamplePage,
    SampleQueryRequest,
    SampleRecord,
)
from lightly_studio.models.sequence import SampleSequenceLinkView

if TYPE_CHECKING:
    from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery


class SampleTransport(Protocol):
    """Gets, queries and changes samples."""

    def get_records(
        self, sample_type: SampleType, sample_ids: Sequence[UUID], include: Sequence[SampleInclude]
    ) -> list[SampleRecord]:
        """Get the records of samples of one type by ID, with the included data.

        The records are in the order of `sample_ids`. IDs without a sample of the type are not
        in the result. An ID that is in `sample_ids` two times gives two records.

        Raises:
            ValueError: If the sample type has no records.
        """

    def get_group_component(self, group_sample_id: UUID, key: str) -> SampleRecord | None:
        """Get the record of a component of a group sample, without included data.

        Returns:
            The record of the component sample. None if the group has no sample for the key.

        Raises:
            KeyError: If the key is not in the group schema.
            ValueError: If the component sample has no record of the component type.
        """

    def query(self, collection_id: UUID, request: SampleQueryRequest) -> SamplePage:
        """Get one page of the image, video, video frame or group samples that match a request.

        Raises:
            ValueError: If the samples of the collection are not images, videos, video frames or
                groups, the cursor is not valid, or an include value is not supported. The
                local transport also raises it if the collection does not exist.
            httpx.HTTPStatusError: In remote mode, if the collection does not exist.
            QueryExprError: If the query uses an unknown field.
        """

    # TODO(Iunir, 11/2026): Remove the SQL methods when the transport sends the queries of all
    # sample types and `filter_by_sample_ids` is removed.
    def iter_sql_records(
        self,
        collection_id: UUID,
        sample_type: SampleType,
        query: SqlSampleQuery,
        include: Sequence[SampleInclude],
    ) -> Iterator[list[SampleRecord]]:
        """Iterate over the records of the samples of a collection that match a SQL query.

        Gives one page of records at a time, with the included data. Only the local transport
        supports it, because the query holds SQL expressions. Use it for the queries that
        `query` cannot send.

        Raises:
            NotImplementedError: If the transport is not local, or the sample type has no SQL
                query.
        """

    def get_sql_sample_ids(
        self, collection_id: UUID, sample_type: SampleType, query: SqlSampleQuery
    ) -> list[UUID]:
        """Get the IDs of the samples of a collection that match a SQL query, in query order.

        Only the local transport supports it, as `iter_sql_records`.

        Raises:
            NotImplementedError: If the transport is not local, or the sample type has no SQL
                query.
        """

    def get_image_ids_by_paths(
        self, collection_id: UUID, file_paths: Sequence[str]
    ) -> dict[str, UUID]:
        """Get the sample IDs of the images of a collection by file path.

        Callers pass absolute, normalized paths. The lookup compares them exactly to the
        stored image paths. Paths without an image in the collection are not in the result.
        """

    def get_video_ids_by_stems(self, collection_id: UUID) -> dict[str, UUID]:
        """Get the sample IDs of all videos of a collection by file name stem.

        Raises:
            ValueError: If two videos of the collection have the same stem.
        """

    def get_mcap_sequences(self, dataset_id: UUID) -> list[McapSequenceRecordingView]:
        """Get the MCAP sequences of a dataset with their recordings, ordered by creation time.

        An unknown dataset gives an empty list locally, and a `NotFoundError` over HTTP.
        """

    def get_recording(self, recording_id: UUID) -> RecordingView | None:
        """Get an MCAP recording by ID, or None if it does not exist."""

    def get_sequence_samples(self, sequence_sample_id: UUID) -> list[SampleSequenceLinkView]:
        """Get the samples in the slots of a sequence, ordered by `seq_number`.

        An unknown sequence gives an empty list locally, and a `NotFoundError` over HTTP.
        """

    def update_fields(
        self, sample_type: SampleType, sample_fields: Sequence[tuple[UUID, Mapping[str, Any]]]
    ) -> None:
        """Set fields of samples of one sample type, for example the width of images.

        Args:
            sample_type: The type of the samples.
            sample_fields: Pairs of a sample ID and the new field values, for example
                `{"width": 640}`.

        Raises:
            ValueError: If samples of the type have no fields to set, a field cannot be set, or
                a value does not have the type of its field.
        """
