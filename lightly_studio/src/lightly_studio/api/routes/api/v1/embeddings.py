"""v1 routes to upload and to download the embeddings of samples, and to store embedders."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from fastapi.responses import StreamingResponse

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.embed import embedding_arrow, embedding_storage
from lightly_studio.embed.remote.errors import RemoteEmbedderError
from lightly_studio.errors import NotFoundError
from lightly_studio.models.dataset import DatasetTable
from lightly_studio.models.embedding_model import RemoteEmbedderRegisterRequest
from lightly_studio.models.sample_query import EmbeddingQueryBody
from lightly_studio.resolvers import collection_resolver
from lightly_studio.services import embedding_query_service, remote_embedder_service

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
    """Stream the embeddings of the matching samples, in the order of the request.

    The collection has images, videos, video frames or groups. The response is an Arrow stream
    with the columns `sample_id` and `vector`. A collection that does not exist gives status 404.
    A collection with samples of another type, or an embedding model that does not exist, gives
    status 400.
    """
    # Avoid SessionDep: it keeps a connection open until the download ends.
    return StreamingResponse(
        content=embedding_query_service.stream_embeddings(collection_id=collection_id, query=body),
        media_type=embedding_arrow.MEDIA_TYPE,
    )


@embeddings_router.post(
    "/datasets/{dataset_id}/embedding_models:registerRemote",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.SETTINGS_WRITE))],
)
def v1_register_remote_embedder(
    session: SessionDep, dataset_id: UUID, request: RemoteEmbedderRegisterRequest
) -> None:
    """Store a remote embedding server for the embedding space that it produces.

    The server calls the embedding server, because it embeds the search queries later. A
    dataset that does not exist gives status 404. An embedding server that cannot be reached
    or used, or that produces a space that the dataset does not hold, gives status 400 with the
    reason. Nothing is stored then.
    """
    if session.get(DatasetTable, dataset_id) is None:
        raise NotFoundError(f"Dataset with ID {dataset_id} not found.")
    try:
        remote_embedder_service.register_remote_embedder(
            session=session, dataset_id=dataset_id, url=request.url, api_key=request.api_key
        )
    except RemoteEmbedderError as error:
        # The global handler hides the reason behind a 502. The caller must see it.
        raise ValueError(str(error)) from error
