"""Sample transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any
from uuid import UUID

import httpx

from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import (
    GroupSampleRecord,
    ImageSampleRecord,
    McapSampleRecord,
    SampleBatchGetRequest,
    SampleInclude,
    SamplePage,
    SampleQueryRequest,
    SampleRecord,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.transport.remote import http_requests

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
        """Get one page of the image or group samples of a collection that match a request.

        Raises:
            ValueError: If the collection does not exist, or the server rejects the request with
                status 400 or 422.
        """
        try:
            body = http_requests.post(
                client=self._client,
                path=f"/collections/{collection_id}/samples:query",
                body=request.model_dump(mode="json"),
            )
        except httpx.HTTPStatusError as error:
            if not http_requests.is_resource_not_found(response=error.response):
                raise
            # The local transport raises a ValueError for an unknown collection.
            raise ValueError(f"Collection with ID {collection_id} not found.") from error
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
        """Get the sample IDs of images by path. Not supported over HTTP yet."""
        raise NotImplementedError("Getting images by path over HTTP is not supported yet.")

    def get_video_ids_by_stems(self, collection_id: UUID) -> dict[str, UUID]:
        """Get the sample IDs of videos by stem. Not supported over HTTP yet."""
        raise NotImplementedError("Getting videos by stem over HTTP is not supported yet.")

    def update_fields(
        self, sample_type: SampleType, sample_fields: Sequence[tuple[UUID, Mapping[str, Any]]]
    ) -> None:
        """Set fields of samples. Not supported over HTTP yet."""
        raise NotImplementedError("Setting sample fields over HTTP is not supported yet.")
