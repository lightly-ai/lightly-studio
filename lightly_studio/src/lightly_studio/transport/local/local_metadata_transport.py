"""Metadata transport that calls the resolvers in the same process."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import collection_resolver, metadata_resolver
from lightly_studio.services.sample_services import sample_query_service


class LocalMetadataTransport:
    """Implements `MetadataTransport` with the persistent database session."""

    def get(self, sample_ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
        """Get the metadata of samples, in the order of `sample_ids`.

        A sample without metadata is not in the result.
        """
        rows = metadata_resolver.get_by_sample_ids(
            session=db_manager.persistent_session(), sample_ids=sample_ids
        )
        metadata = {
            row.sample_id: {key: row.get_value(key=key) for key in row.data} for row in rows
        }
        return {sample_id: metadata[sample_id] for sample_id in sample_ids if sample_id in metadata}

    def query(
        self, collection_id: UUID, request: SampleQueryRequest, limit: int | None
    ) -> dict[UUID, dict[str, Any]]:
        """Get the metadata of the matching samples, in the order of the request.

        Raises:
            NotFoundError: If the collection does not exist.
            ValueError: If the sample type of the collection is not supported.
            QueryExprError: If the filter or the sort uses an unknown field.
        """
        session = db_manager.persistent_session()
        collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
        if collection is None:
            raise NotFoundError(f"Collection with ID {collection_id} not found.")
        sample_ids = sample_query_service.get_sample_ids(
            session=session,
            collection_id=collection_id,
            sample_type=collection.sample_type,
            request=request,
            limit=limit,
        )
        return self.get(sample_ids=sample_ids)

    def update(self, sample_metadata: Sequence[tuple[UUID, Mapping[str, Any]]]) -> None:
        """Merge new metadata into the metadata of samples."""
        metadata_resolver.bulk_update_metadata(
            session=db_manager.persistent_session(), sample_metadata=list(sample_metadata)
        )
