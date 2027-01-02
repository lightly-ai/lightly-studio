"""Transport protocol for sample metadata."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol
from uuid import UUID

from lightly_studio.models.sample_query import SampleQueryRequest


class MetadataTransport(Protocol):
    """Gets and changes the metadata of samples."""

    def get(self, sample_ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
        """Get the metadata of samples.

        Values of a complex type, for example `GPSCoordinate`, are objects of that type.

        Returns:
            The metadata for each sample ID, in the order of `sample_ids`. A sample without
            metadata is not in the result.
        """

    def query(
        self, collection_id: UUID, request: SampleQueryRequest, limit: int | None
    ) -> dict[UUID, dict[str, Any]]:
        """Get the metadata of the matching samples, in the order of the request.

        The values are as in `get`. A sample without metadata is not in the result.

        Args:
            collection_id: The ID of the collection.
            request: The filter, the sort and the offset of the samples. The `cursor` and the
                `limit` of the request are not used.
            limit: The maximum number of matching samples. None uses all.

        Returns:
            The metadata for each sample ID.

        Raises:
            ValueError: If the collection has samples of another type than image, video, video
                frame or group. In remote mode, also if the filter or the sort uses an unknown
                field.
            QueryExprError: In local mode, if the filter or the sort uses an unknown field.
            NotFoundError: In local mode, if the collection does not exist.
            httpx.HTTPStatusError: In remote mode, if the collection does not exist.
        """

    def update(self, sample_metadata: Sequence[tuple[UUID, Mapping[str, Any]]]) -> None:
        """Merge new metadata into the metadata of samples.

        Args:
            sample_metadata: Pairs of a sample ID and the metadata to merge, for example
                `{"weather": "cloudy"}`. Keys that are already set get the new value.

        Raises:
            ValueError: If the type of a value is not the type that the key has.
        """
