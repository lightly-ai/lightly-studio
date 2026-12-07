"""Stream the embeddings of the image samples of a collection that match a sample query."""

from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID

from lightly_studio.database import db_manager
from lightly_studio.embed import embedding_arrow, embedding_storage
from lightly_studio.errors import NotFoundError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import EmbeddingQueryBody
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services.sample_services import sample_query_service


def stream_embeddings(collection_id: UUID, query: EmbeddingQueryBody) -> Iterator[bytes]:
    """Get the embeddings of the matching image samples as an Arrow stream.

    The function checks the query and reads the sample IDs in one short session before it
    returns, so a failure raises before the stream starts. The stream has the columns `sample_id`
    and `vector`, in the order of the query, and one record batch for each database read. Each
    read uses its own short session. A sample without an embedding of the model is left out.

    Raises:
        NotFoundError: If the collection does not exist.
        ValueError: If the collection is not an image collection.
        EmbeddingModelNotFoundError: If the collection has no such embedding model.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    with db_manager.session() as session:
        collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
        if collection is None:
            raise NotFoundError(f"Collection with ID {collection_id} not found.")
        if collection.sample_type != SampleType.IMAGE:
            raise ValueError("The embedding query supports only image collections.")
        embedding_model = embedding_storage.get_embedding_model(
            session=session,
            collection_id=collection_id,
            embedding_model_name=query.embedding_model_name,
        )
        sample_ids = sample_query_service.get_sample_ids(
            session=session, collection_id=collection_id, request=query.request, limit=query.limit
        )
        # The model is detached and expired after the session closes.
        embedding_model_id = embedding_model.embedding_model_id
        embedding_model_name = embedding_model.name
        embedding_dimension = embedding_model.embedding_dimension
    return embedding_arrow.write_batches(
        batches=embedding_storage.iter_embeddings(
            embedding_model_id=embedding_model_id,
            embedding_model_name=embedding_model_name,
            embedding_dimension=embedding_dimension,
            sample_ids=sample_ids,
        ),
        embedding_dimension=embedding_dimension,
    )
