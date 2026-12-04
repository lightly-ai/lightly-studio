"""v1 route to upload the embeddings of samples."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.embed import embedding_arrow, embedding_storage

embeddings_router = APIRouter()


@embeddings_router.post(
    "/collections/{collection_id}/embeddings",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.EMBEDDING_WRITE))],
)
def v1_add_embeddings(
    session: SessionDep,
    collection_id: UUID,
    embedding_model_name: str,
    embedding_dimension: Annotated[int, Query(gt=0)],
    body: Annotated[bytes, Body(media_type=embedding_arrow.MEDIA_TYPE)],
) -> None:
    """Store embeddings that were computed outside of LightlyStudio.

    The body is an Arrow stream with the columns `sample_id` and `vector`. The embedding model
    gets created if it does not exist. A collection that does not exist gives status 404. Bad
    embeddings, a sample that is not in the collection, or an embedding model with a different
    dimension give status 400.
    """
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
