"""Stream the metadata of the image samples of a collection that match a sample query."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError
from lightly_studio.metadata import metadata_arrow
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import MetadataQueryBody, MetadataRecord
from lightly_studio.resolvers import collection_resolver, metadata_resolver
from lightly_studio.services.sample_services import sample_query_service
from lightly_studio.utils import batching

METADATA_READ_BATCH_SIZE = 1024


def stream_metadata(collection_id: UUID, query: MetadataQueryBody) -> Iterator[bytes]:
    """Get the metadata of the matching image samples as an Arrow stream.

    The function checks the query and reads the sample IDs in one short session before it
    returns, so a failure raises before the stream starts. The stream has the columns `sample_id`
    and `metadata`, in the order of the query. Each database read uses its own short session.
    Each read gives one record batch, also when no sample of the read has metadata, so the stream
    sends bytes while it reads. A sample without metadata is left out.

    Raises:
        NotFoundError: If the collection does not exist.
        ValueError: If the collection is not an image collection.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    with db_manager.session() as session:
        collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
        if collection is None:
            raise NotFoundError(f"Collection with ID {collection_id} not found.")
        if collection.sample_type != SampleType.IMAGE:
            raise ValueError("The metadata query supports only image collections.")
        sample_ids = sample_query_service.get_sample_ids(
            session=session,
            collection_id=collection_id,
            sample_type=SampleType.IMAGE,
            request=query.request,
            limit=query.limit,
        )
    return metadata_arrow.write_batches(batches=_iter_metadata(sample_ids=sample_ids))


def _iter_metadata(sample_ids: Sequence[UUID]) -> Iterator[dict[UUID, MetadataRecord]]:
    """Read the metadata in batches, in the order of `sample_ids`. A batch can be empty.

    Each batch reads in its own short session, closed before the batch is yielded, so a slow
    consumer holds no database connection.
    """
    for batch in batching.batched(items=sample_ids, batch_size=METADATA_READ_BATCH_SIZE):
        with db_manager.session() as session:
            rows = metadata_resolver.get_by_sample_ids(session=session, sample_ids=batch)
            records = {
                row.sample_id: MetadataRecord(data=row.data, metadata_schema=row.metadata_schema)
                for row in rows
            }
        yield {sample_id: records[sample_id] for sample_id in batch if sample_id in records}
