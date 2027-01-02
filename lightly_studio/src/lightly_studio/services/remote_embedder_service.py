"""Store the remote embedding server of an embedding space of a dataset."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.embed import embedder_config
from lightly_studio.embed.embedder_config import EmbedderConfig
from lightly_studio.embed.remote.errors import RemoteEmbedderConfigError
from lightly_studio.models.embedding_model import EmbeddingModelTable
from lightly_studio.resolvers import embedding_model_resolver


def register_remote_embedder(
    session: Session, dataset_id: UUID, url: str, api_key: str | None
) -> None:
    """Store the embedding server at `url` for the embedding space that it produces.

    The function calls the server from this process. It stores the URL and the key only if
    the dataset holds the space of the server with the same dimension.

    Args:
        session: The database session.
        dataset_id: The dataset whose embedding space the server produces.
        url: The base URL of the embedding server.
        api_key: The bearer token of the server, or None if the server needs none.

    Raises:
        RemoteEmbedderError: If the server cannot be reached or used, or produces an
            embedding space that the dataset does not hold with the same dimension.
    """
    spec = embedder_config.describe_remote(url=url, api_key=api_key)
    embedding_model = _get_embedding_model(
        session=session, dataset_id=dataset_id, space_key=spec.space_key
    )
    config = EmbedderConfig(
        dataset_id=dataset_id,
        space_key=embedding_model.name,
        dimension=embedding_model.embedding_dimension,
        url=url,
        api_key=api_key,
    )
    embedder_config.check_identity(spec=spec, config=config)
    embedding_model_resolver.set_remote_embedder(
        session=session,
        embedding_model_id=embedding_model.embedding_model_id,
        url=url,
        api_key=api_key,
    )


def _get_embedding_model(session: Session, dataset_id: UUID, space_key: str) -> EmbeddingModelTable:
    """Get the embedding model of a space in a dataset.

    Raises:
        RemoteEmbedderConfigError: If the dataset holds no embeddings in the space.
    """
    embedding_models = embedding_model_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset_id
    )
    for embedding_model in embedding_models:
        if embedding_model.name == space_key:
            return embedding_model
    known_spaces = [embedding_model.name for embedding_model in embedding_models]
    raise RemoteEmbedderConfigError(
        f"The embedding server produces space {space_key!r}, which the dataset does not hold. "
        f"Known spaces: {known_spaces}."
    )
