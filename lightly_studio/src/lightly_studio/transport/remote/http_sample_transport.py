"""Sample transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any
from uuid import UUID

import httpx
import numpy as np

from lightly_studio.errors import NotFoundError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_sequence import McapSequenceRecordingView
from lightly_studio.models.recording import RecordingView
from lightly_studio.models.sample_query import (
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    SampleBatchGetRequest,
    SampleFieldsUpdate,
    SampleFieldsUpdateRequest,
    SampleInclude,
    SampleLookupRequest,
    SampleLookupResponse,
    SamplePage,
    SampleQueryRequest,
    SampleRecord,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.sequence import SampleSequenceLinkView
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.transport.remote import http_requests
from lightly_studio.utils import batching

if TYPE_CHECKING:
    from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery

# The sample type of a request or a response gives the class of its records.
_RECORD_CLASSES: dict[SampleType, type[SampleRecord]] = {
    SampleType.IMAGE: ImageSampleRecord,
    SampleType.VIDEO: VideoSampleRecord,
    SampleType.VIDEO_FRAME: VideoFrameSampleRecord,
    SampleType.GROUP: GroupSampleRecord,
    SampleType.MCAP: McapSampleRecord,
}


class HttpSampleTransport:
    """Implements `SampleTransport` over HTTP."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def get_records(
        self, sample_type: SampleType, sample_ids: Sequence[UUID], include: Sequence[SampleInclude]
    ) -> list[SampleRecord]:
        """Get the records of samples of one type by ID, with the included data.

        Sends one request for each `MAX_SAMPLE_IDS_PER_REQUEST` IDs.
        """
        record_class = _RECORD_CLASSES.get(sample_type)
        if record_class is None:
            raise ValueError(f"Samples of type '{sample_type.value}' have no records.")
        records: list[SampleRecord] = []
        for start in range(0, len(sample_ids), MAX_SAMPLE_IDS_PER_REQUEST):
            batch = sample_ids[start : start + MAX_SAMPLE_IDS_PER_REQUEST]
            request = SampleBatchGetRequest.model_validate(
                {"sample_type": sample_type, "sample_ids": batch, "include": include}
            )
            body = http_requests.post(
                client=self._client, path="/samples:batchGet", body=request.model_dump(mode="json")
            )
            records.extend(record_class.model_validate(sample) for sample in body["samples"])
        return records

    def get_group_component(self, group_sample_id: UUID, key: str) -> SampleRecord | None:
        """Get the record of a component of a group sample, without included data."""
        body = http_requests.get(
            client=self._client,
            path=f"/samples/{group_sample_id}/component",
            params={"key": key},
        )
        if body is None:
            raise KeyError(
                f"Component with key '{key}' does not exist for group sample with id "
                f"'{group_sample_id}'."
            )
        if body["sample"] is None:
            return None
        record_class = _RECORD_CLASSES[SampleType(body["sample_type"])]
        return record_class.model_validate(body["sample"])

    def query(self, collection_id: UUID, request: SampleQueryRequest) -> SamplePage:
        """Get one page of the image, video, video frame or group samples that match a request.

        Raises:
            ValueError: If the server rejects the request with status 400 or 422.
            httpx.HTTPStatusError: If the server fails, or the collection does not exist.
        """
        body = http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}/samples:query",
            body=request.model_dump(mode="json"),
        )
        # A server of version 1.6.0 or older sends no sample type and only image pages.
        sample_type = SampleType(body.get("sample_type", SampleType.IMAGE))
        record_class = _RECORD_CLASSES[sample_type]
        samples = [record_class.model_validate(sample) for sample in body["samples"]]
        return SamplePage.model_validate(
            {"sample_type": sample_type, "samples": samples, "next_cursor": body.get("next_cursor")}
        )

    def iter_sql_records(
        self,
        collection_id: UUID,
        sample_type: SampleType,
        query: SqlSampleQuery,
        include: Sequence[SampleInclude],
    ) -> Iterator[list[SampleRecord]]:
        """Iterate over the records of a SQL query. Not supported over HTTP."""
        raise NotImplementedError("SQL queries over HTTP are not supported.")

    def get_sql_sample_ids(
        self, collection_id: UUID, sample_type: SampleType, query: SqlSampleQuery
    ) -> list[UUID]:
        """Get the sample IDs of a SQL query. Not supported over HTTP."""
        raise NotImplementedError("SQL queries over HTTP are not supported.")

    def get_image_ids_by_paths(
        self, collection_id: UUID, file_paths: Sequence[str]
    ) -> dict[str, UUID]:
        """Get the sample IDs of the images of a collection by absolute file path.

        Sends one request for each `MAX_SAMPLE_IDS_PER_REQUEST` paths. Paths without an image in
        the collection are not in the result.
        """
        ids_by_path: dict[str, UUID] = {}
        for batch in batching.batched(items=file_paths, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path=f"/collections/{collection_id}/samples:lookup",
                body=SampleLookupRequest(file_paths=batch).model_dump(mode="json"),
            )
            ids_by_path.update(SampleLookupResponse.model_validate(body).sample_ids)
        return ids_by_path

    def get_video_ids_by_stems(self, collection_id: UUID) -> dict[str, UUID]:
        """Get the sample IDs of all videos of a collection by file name stem.

        Raises:
            ValueError: If two videos of the collection have the same stem.
        """
        body = http_requests.get(
            client=self._client, path=f"/collections/{collection_id}/video_stems"
        )
        return SampleLookupResponse.model_validate(body).sample_ids

    def get_mcap_sequences(self, dataset_id: UUID) -> list[McapSequenceRecordingView]:
        """Get the MCAP sequences of a dataset with their recordings, ordered by creation time.

        Raises:
            NotFoundError: If the dataset does not exist.
        """
        body = http_requests.get(client=self._client, path=f"/datasets/{dataset_id}/mcap_sequences")
        if body is None:
            raise NotFoundError(f"Dataset with ID {dataset_id} not found.")
        return [McapSequenceRecordingView.model_validate(sequence) for sequence in body]

    def get_recording(self, recording_id: UUID) -> RecordingView | None:
        """Get an MCAP recording by ID, or None if it does not exist."""
        body = http_requests.get(client=self._client, path=f"/recordings/{recording_id}")
        return None if body is None else RecordingView.model_validate(obj=body)

    def get_sequence_samples(self, sequence_sample_id: UUID) -> list[SampleSequenceLinkView]:
        """Get the samples in the slots of a sequence, ordered by `seq_number`.

        Raises:
            NotFoundError: If the sequence does not exist.
        """
        body = http_requests.get(
            client=self._client, path=f"/sequences/{sequence_sample_id}/samples"
        )
        if body is None:
            raise NotFoundError(f"Sequence with ID {sequence_sample_id} not found.")
        return [SampleSequenceLinkView.model_validate(link) for link in body]

    def update_fields(
        self, sample_type: SampleType, sample_fields: Sequence[tuple[UUID, Mapping[str, Any]]]
    ) -> None:
        """Set fields of samples of one sample type.

        Each request sets up to `MAX_SAMPLE_IDS_PER_REQUEST` samples, and the server commits it on
        its own. If a request fails, the samples of the earlier requests keep their new fields.

        Raises:
            ValueError: If samples of the type have no fields to set, a field cannot be set, or
                a value does not have the type of its field.
        """
        for batch in batching.batched(items=sample_fields, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            request = SampleFieldsUpdateRequest(
                sample_type=sample_type,
                samples=[
                    SampleFieldsUpdate(sample_id=sample_id, fields=_json_fields(fields=fields))
                    for sample_id, fields in batch
                ],
            )
            http_requests.post(
                client=self._client,
                path="/samples:updateFields",
                body=request.model_dump(mode="json"),
            )


def _json_fields(fields: Mapping[str, Any]) -> dict[str, Any]:
    # JSON cannot keep a numpy scalar. The local transport accepts it.
    return {
        name: value.item() if isinstance(value, np.generic) else value
        for name, value in fields.items()
    }
