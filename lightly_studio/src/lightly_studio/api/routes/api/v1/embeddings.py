"""v1 routes to upload and to download the embeddings of samples."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from fastapi.responses import StreamingResponse

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.database import db_manager
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.embed import embedding_arrow, embedding_storage
from lightly_studio.errors import NotFoundError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import EmbeddingQueryBody
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services.sample_services import sample_query_service

embeddings_router = APIRouter()
# pgvector stores at most 16000 dimensions in a `vector` column.
_MAX_EMBEDDING_DIMENSION = 16_000


@embeddings_router.post(
    "/collections/{collection_id}/embeddings",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.EMBEDDING_WRITE))],
)
def v1_add_embeddings(
    session: SessionDep,
    collection_id: UUID,
    embedding_model_name: str,
    embedding_dimension: Annotated[int, Query(gt=0, le=_MAX_EMBEDDING_DIMENSION)],
    body: Annotated[bytes, Body(media_type=embedding_arrow.MEDIA_TYPE)],
) -> None:
    """Store embeddings that were computed outside of LightlyStudio.

    The body is an Arrow stream with the columns `sample_id` and `vector`, and at most
    `embedding_arrow.MAX_SAMPLES_PER_STREAM` rows. A stream with rows creates the embedding
    model if it does not exist. A collection that does not exist gives status 404, also for a
    bad body. A bad body, bad embeddings, a sample that is not in the collection, or an
    embedding model with a different dimension give status 400.
    """
    if collection_resolver.get_by_id(session=session, collection_id=collection_id) is None:
        raise NotFoundError(f"Collection with ID {collection_id} not found.")
    sample_ids, embeddings = embedding_arrow.read_stream(
        content=body, embedding_dimension=embedding_dimension
    )
    embedding_storage.add_embeddings(
        session=session,
        collection_id=collection_id,
        embedding_model_name=embedding_model_name,
        sample_ids=sample_ids,
        embeddings=embeddings,
    )


@embeddings_router.post(
    "/collections/{collection_id}/embeddings:query", response_class=StreamingResponse
)
def v1_query_embeddings(collection_id: UUID, body: EmbeddingQueryBody) -> StreamingResponse:
    """Stream the embeddings of the matching image samples, in the order of the request.

    The response is an Arrow stream with the columns `sample_id` and `vector`, one record batch
    for each database read. A sample without an embedding of the model is left out. A collection
    that does not exist gives status 404. A collection that is not an image collection, or an
    embedding model that does not exist, gives status 400.
    """
    # Avoid SessionDep: it keeps a connection open until the download ends.
    with db_manager.session() as session:
        collection = collections.get_collection(session=session, collection_id=collection_id)
        if collection.sample_type != SampleType.IMAGE:
            raise ValueError("The embedding query supports only image collections.")
        embedding_model = embedding_storage.get_embedding_model(
            session=session,
            collection_id=collection_id,
            embedding_model_name=body.embedding_model_name,
        )
        sample_ids = sample_query_service.get_sample_ids(
            session=session, collection_id=collection_id, request=body.request, limit=body.limit
        )
    return StreamingResponse(
        content=embedding_arrow.write_batches(
            batches=embedding_storage.iter_embeddings(
                embedding_model=embedding_model, sample_ids=sample_ids
            ),
            embedding_dimension=embedding_model.embedding_dimension,
        ),
        media_type=embedding_arrow.MEDIA_TYPE,
    )
