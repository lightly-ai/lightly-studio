"""Sample transport that calls the services in the same process."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_sequence import McapSequenceRecordingView
from lightly_studio.models.recording import RecordingView
from lightly_studio.models.sample_query import (
    DEFAULT_PAGE_SIZE,
    SampleInclude,
    SamplePage,
    SampleQueryRequest,
    SampleRecord,
)
from lightly_studio.models.sequence import SampleSequenceLinkView
from lightly_studio.resolvers import (
    image_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sample_resolver,
    sequence_resolver,
    video_resolver,
)
from lightly_studio.services.sample_services import (
    dataset_query_service,
    sample_query_service,
    sample_records,
)
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery
from lightly_studio.utils import batching


class LocalSampleTransport:
    """Implements `SampleTransport` with the persistent database session."""

    def get_records(
        self, sample_type: SampleType, sample_ids: Sequence[UUID], include: Sequence[SampleInclude]
    ) -> list[SampleRecord]:
        """Get the records of samples of one type by ID, with the included data."""
        return sample_records.get_records(
            session=db_manager.persistent_session(),
            sample_type=sample_type,
            sample_ids=sample_ids,
            include=include,
        )

    def get_group_component(self, group_sample_id: UUID, key: str) -> SampleRecord | None:
        """Get the record of a component of a group sample, without included data."""
        component = sample_records.get_group_component(
            session=db_manager.persistent_session(), group_sample_id=group_sample_id, key=key
        )
        return component.sample

    def query(self, collection_id: UUID, request: SampleQueryRequest) -> SamplePage:
        """Get one page of the image, video, video frame or group samples that match a request."""
        return sample_query_service.query_samples(
            session=db_manager.persistent_session(), collection_id=collection_id, request=request
        )

    def iter_sql_records(
        self,
        collection_id: UUID,
        sample_type: SampleType,
        query: SqlSampleQuery,
        include: Sequence[SampleInclude],
    ) -> Iterator[list[SampleRecord]]:
        """Iterate over the records of the samples that match a SQL query, one page at a time."""
        session = db_manager.persistent_session()
        rows = dataset_query_service.get_samples(
            session=session, collection_id=collection_id, sample_type=sample_type, query=query
        )
        # Load the included data of a page of samples at once, not for each sample.
        for page in batching.batched(items=rows, batch_size=DEFAULT_PAGE_SIZE):
            yield sample_records.to_records(session=session, rows=page, include=include)

    def get_sql_sample_ids(
        self, collection_id: UUID, sample_type: SampleType, query: SqlSampleQuery
    ) -> list[UUID]:
        """Get the IDs of the samples that match a SQL query, in query order."""
        rows = dataset_query_service.get_samples(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            sample_type=sample_type,
            query=query,
        )
        return [row.sample_id for row in rows]

    def get_image_ids_by_paths(
        self, collection_id: UUID, file_paths: Sequence[str]
    ) -> dict[str, UUID]:
        """Get the sample IDs of the images of a collection by absolute file path."""
        return image_resolver.get_sample_ids_by_paths(
            session=db_manager.persistent_session(),
            collection_id=collection_id,
            file_paths_abs=file_paths,
        )

    def get_video_ids_by_stems(self, collection_id: UUID) -> dict[str, UUID]:
        """Get the sample IDs of all videos of a collection by file name stem."""
        return video_resolver.get_sample_ids_by_stems(
            session=db_manager.persistent_session(), collection_id=collection_id
        )

    def get_mcap_sequences(self, dataset_id: UUID) -> list[McapSequenceRecordingView]:
        """Get the MCAP sequences of a dataset with their recordings."""
        sequences = mcap_group_sequence_resolver.get_all_by_dataset_id(
            session=db_manager.persistent_session(), dataset_id=dataset_id
        )
        return [McapSequenceRecordingView.model_validate(sequence) for sequence in sequences]

    def get_recording(self, recording_id: UUID) -> RecordingView | None:
        """Get an MCAP recording by ID, or None if it does not exist."""
        recording = recording_resolver.get_by_id(
            session=db_manager.persistent_session(), recording_id=recording_id
        )
        return None if recording is None else RecordingView.model_validate(obj=recording)

    def get_sequence_samples(self, sequence_sample_id: UUID) -> list[SampleSequenceLinkView]:
        """Get the samples in the slots of a sequence, ordered by `seq_number`."""
        links = sequence_resolver.get_sample_links(
            session=db_manager.persistent_session(), sequence_sample_id=sequence_sample_id
        )
        return [SampleSequenceLinkView.model_validate(link) for link in links]

    def update_fields(
        self, sample_type: SampleType, sample_fields: Sequence[tuple[UUID, Mapping[str, Any]]]
    ) -> None:
        """Set fields of samples of one sample type."""
        sample_resolver.update_fields(
            session=db_manager.persistent_session(),
            sample_type=sample_type,
            sample_fields=sample_fields,
        )
