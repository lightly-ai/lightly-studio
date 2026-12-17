from __future__ import annotations

import logging
import uuid
from uuid import UUID

import numpy as np
import pytest
from fastapi.testclient import TestClient
from lightly_studio_serve import server
from lightly_studio_serve.embedder import (
    Capability,
    ImageCropPathEmbedder,
    ImagePathEmbedder,
    TextEmbedder,
)
from lightly_studio_serve.types import EmbeddingResult, EmbeddingSpaceSpec, ImageCrop
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.embed import default_embedder, embedder_config, embedder_registry
from lightly_studio.embed.embedder_registry import EmbedderRegistry
from lightly_studio.embed.errors import (
    MissingCapabilityError,
    NoDefaultEmbeddingModelError,
    RemoteEmbedderUnavailableError,
)
from lightly_studio.embed.random_embedder import RandomEmbedder
from lightly_studio.embed.remote import connection
from lightly_studio.embed.remote.errors import RemoteEmbedderUnreachableError
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    embedding_model_resolver,
)
from tests.helpers_resolvers import create_collection, create_embedding_model


class _ServerTextEmbedder(TextEmbedder):
    def embedding_space_spec(self) -> EmbeddingSpaceSpec:
        return EmbeddingSpaceSpec(space_key="acme/model@v1", dimension=2)

    def embed_text(self, texts: list[str]) -> EmbeddingResult:
        return EmbeddingResult(
            embeddings=np.zeros((len(texts), 2), dtype=np.float32),
            kept_indices=list(range(len(texts))),
        )


class _PathEmbedder(ImagePathEmbedder):
    """Embeds image paths, but not crops."""

    def __init__(self, space_key: str, dimension: int) -> None:
        self._spec = EmbeddingSpaceSpec(space_key=space_key, dimension=dimension)

    def embedding_space_spec(self) -> EmbeddingSpaceSpec:
        return self._spec

    def embed_images(self, paths: list[str]) -> EmbeddingResult:
        return _zeros(count=len(paths), dimension=self._spec.dimension)


class _CropEmbedder(_PathEmbedder, ImageCropPathEmbedder):
    def embed_image_crops(self, crops: list[ImageCrop]) -> EmbeddingResult:
        return _zeros(count=len(crops), dimension=self._spec.dimension)


def test_resolve_default_embedder__uses_existing_default(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    embedder = RandomEmbedder(dimension=3)
    registry = EmbedderRegistry()
    registry.register(embedder=embedder)
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    # The default model's name matches the registered embedder's space, so it is selected.
    model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="random_model",
        embedding_dimension=3,
        set_as_default=True,
    )

    result = default_embedder.resolve_default_embedder(
        session=db_session,
        collection_id=collection.collection_id,
        embedder_type=ImagePathEmbedder,
    )

    assert result == (embedder, model.embedding_model_id)
    # No extra model is registered.
    linked = collection_embedding_model_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection.collection_id
    )
    assert linked == [model.embedding_model_id]


def test_resolve_default_embedder__registers_bootstrap_when_no_default(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    embedder = RandomEmbedder(dimension=3)
    registry = EmbedderRegistry()
    registry.register(embedder=embedder)
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)

    result = default_embedder.resolve_default_embedder(
        session=db_session,
        collection_id=collection.collection_id,
        embedder_type=ImagePathEmbedder,
    )

    assert result is not None
    returned_embedder, model_id = result
    assert returned_embedder is embedder
    # The embedder's space is registered and becomes the collection default.
    registered = embedding_model_resolver.get_by_id(session=db_session, embedding_model_id=model_id)
    assert registered is not None
    assert registered.name == "random_model"
    assert registered.embedding_dimension == 3
    assert (
        collection_embedding_model_resolver.get_default_by_collection_id(
            session=db_session, collection_id=collection.collection_id
        )
        == model_id
    )


def test_resolve_default_embedder__default_dimension_mismatch_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    # The embedder shares the space but produces a different dimension.
    registry = EmbedderRegistry()
    registry.register(embedder=RandomEmbedder(dimension=3))
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="random_model",
        embedding_dimension=8,
        set_as_default=True,
    )

    with pytest.raises(ValueError, match=r"does not match"):
        default_embedder.resolve_default_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=ImagePathEmbedder,
        )


def test_resolve_default_embedder__bootstrap_dimension_mismatch_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    registry = EmbedderRegistry()
    registry.register(embedder=RandomEmbedder(dimension=3))
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    # The dataset already has the bootstrap space registered with a different dimension, but the
    # collection has no default: a wrongly registered embedder.
    create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="random_model",
        embedding_dimension=8,
        set_as_default=False,
    )

    with pytest.raises(
        ValueError, match=r"Embedding model 'random_model' has dimension 8, not 3\."
    ):
        default_embedder.resolve_default_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=ImagePathEmbedder,
        )


def test_resolve_default_embedder__none_when_no_embedder(
    db_session: Session, mocker: MockerFixture, caplog: pytest.LogCaptureFixture
) -> None:
    collection = create_collection(session=db_session)
    # The registry has no embedder for the requested capability.
    registry = EmbedderRegistry()
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)

    with caplog.at_level(logging.WARNING):
        result = default_embedder.resolve_default_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=TextEmbedder,
        )

    assert result is None
    assert "No embedding model loaded" in caplog.text


def test_resolve_default_embedder__missing_collection_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    registry = EmbedderRegistry()
    registry.register(embedder=RandomEmbedder())
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)

    with pytest.raises(ValueError, match=r"could not be found"):
        default_embedder.resolve_default_embedder(
            session=db_session,
            collection_id=uuid.uuid4(),
            embedder_type=ImagePathEmbedder,
        )


def test_resolve_default_embedder__uses_parent_space(
    db_session: Session, mocker: MockerFixture
) -> None:
    parent = create_collection(session=db_session)
    child = create_collection(session=db_session, parent_collection_id=parent.collection_id)
    parent_embedder = _CropEmbedder(space_key="parent_model", dimension=2)
    registry = EmbedderRegistry()
    # The parent's embedder is available, but it is not a bootstrap
    registry.register(embedder=parent_embedder, bootstrap_for=set())
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    _patch_builtin(mocker=mocker, embedder=_CropEmbedder(space_key="mobileclip_s0", dimension=4))
    parent_model = create_embedding_model(
        session=db_session,
        collection_id=parent.collection_id,
        embedding_model_name="parent_model",
        embedding_dimension=2,
        set_as_default=True,
    )

    result = default_embedder.resolve_default_embedder(
        session=db_session,
        collection_id=child.collection_id,
        embedder_type=ImageCropPathEmbedder,
    )

    assert result == (parent_embedder, parent_model.embedding_model_id)
    assert (
        collection_embedding_model_resolver.get_default_by_collection_id(
            session=db_session, collection_id=child.collection_id
        )
        == parent_model.embedding_model_id
    )


def test_resolve_default_embedder__parent_space_unavailable_skips(
    db_session: Session, mocker: MockerFixture, caplog: pytest.LogCaptureFixture
) -> None:
    parent = create_collection(session=db_session)
    child = create_collection(
        session=db_session,
        collection_name="boxes",
        parent_collection_id=parent.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    # No embedder serves the space of the parent
    registry = EmbedderRegistry()
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    _patch_builtin(mocker=mocker, embedder=_CropEmbedder(space_key="mobileclip_s0", dimension=4))
    parent_model = create_embedding_model(
        session=db_session,
        collection_id=parent.collection_id,
        embedding_model_name="parent_model",
        embedding_dimension=2,
        set_as_default=True,
    )

    with caplog.at_level(logging.WARNING):
        result = default_embedder.resolve_default_embedder(
            session=db_session,
            collection_id=child.collection_id,
            embedder_type=ImageCropPathEmbedder,
        )

    assert result is None
    assert "parent_model" in caplog.text
    assert "annotation source 'boxes'" in caplog.text
    assert (
        collection_embedding_model_resolver.get_default_by_collection_id(
            session=db_session, collection_id=child.collection_id
        )
        is None
    )

    # A later call uses the space of the parent when its embedder is available
    parent_embedder = _CropEmbedder(space_key="parent_model", dimension=2)
    registry.register(embedder=parent_embedder, bootstrap_for=set())

    result = default_embedder.resolve_default_embedder(
        session=db_session,
        collection_id=child.collection_id,
        embedder_type=ImageCropPathEmbedder,
    )

    assert result == (parent_embedder, parent_model.embedding_model_id)


def test_resolve_default_embedder__parent_space_lacks_capability_uses_bootstrap(
    db_session: Session, mocker: MockerFixture, caplog: pytest.LogCaptureFixture
) -> None:
    parent = create_collection(session=db_session)
    child = create_collection(
        session=db_session,
        collection_name="boxes",
        parent_collection_id=parent.collection_id,
        sample_type=SampleType.ANNOTATION,
    )
    registry = EmbedderRegistry()
    # The parent's embedder embeds image paths, but not crops
    registry.register(
        embedder=_PathEmbedder(space_key="parent_model", dimension=2), bootstrap_for=set()
    )
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    builtin = _CropEmbedder(space_key="mobileclip_s0", dimension=4)
    _patch_builtin(mocker=mocker, embedder=builtin)
    create_embedding_model(
        session=db_session,
        collection_id=parent.collection_id,
        embedding_model_name="parent_model",
        embedding_dimension=2,
        set_as_default=True,
    )

    with caplog.at_level(logging.WARNING):
        result = default_embedder.resolve_default_embedder(
            session=db_session,
            collection_id=child.collection_id,
            embedder_type=ImageCropPathEmbedder,
        )

    assert result is not None
    returned_embedder, model_id = result
    assert returned_embedder is builtin
    assert "parent_model" in caplog.text
    assert "annotation source 'boxes'" in caplog.text
    registered = embedding_model_resolver.get_by_id(session=db_session, embedding_model_id=model_id)
    assert registered is not None
    assert registered.name == "mobileclip_s0"


def test_resolve_default_embedder__parent_without_default_uses_bootstrap(
    db_session: Session, mocker: MockerFixture
) -> None:
    parent = create_collection(session=db_session)
    child = create_collection(session=db_session, parent_collection_id=parent.collection_id)
    mocker.patch.object(embedder_registry, "get_registry", return_value=EmbedderRegistry())
    builtin = _CropEmbedder(space_key="mobileclip_s0", dimension=4)
    _patch_builtin(mocker=mocker, embedder=builtin)

    result = default_embedder.resolve_default_embedder(
        session=db_session,
        collection_id=child.collection_id,
        embedder_type=ImageCropPathEmbedder,
    )

    assert result is not None
    returned_embedder, model_id = result
    assert returned_embedder is builtin
    registered = embedding_model_resolver.get_by_id(session=db_session, embedding_model_id=model_id)
    assert registered is not None
    assert registered.name == "mobileclip_s0"


def test_resolve_default_embedder__registered_bootstrap_wins_over_parent_space(
    db_session: Session, mocker: MockerFixture
) -> None:
    parent = create_collection(session=db_session)
    child = create_collection(session=db_session, parent_collection_id=parent.collection_id)
    registry = EmbedderRegistry()
    registry.register(
        embedder=_CropEmbedder(space_key="parent_model", dimension=2), bootstrap_for=set()
    )
    bootstrap = RandomEmbedder(dimension=3)
    registry.register(embedder=bootstrap, bootstrap_for={Capability.IMAGE_CROP_PATH})
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    create_embedding_model(
        session=db_session,
        collection_id=parent.collection_id,
        embedding_model_name="parent_model",
        embedding_dimension=2,
        set_as_default=True,
    )

    result = default_embedder.resolve_default_embedder(
        session=db_session,
        collection_id=child.collection_id,
        embedder_type=ImageCropPathEmbedder,
    )

    assert result is not None
    returned_embedder, model_id = result
    assert returned_embedder is bootstrap
    registered = embedding_model_resolver.get_by_id(session=db_session, embedding_model_id=model_id)
    assert registered is not None
    assert registered.name == "random_model"


def test_resolve_query_embedder__uses_existing_default(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    embedder = RandomEmbedder(dimension=3)
    registry = EmbedderRegistry()
    registry.register(embedder=embedder)
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    # The default model's name matches the registered embedder's space, so it is selected.
    model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="random_model",
        embedding_dimension=3,
        set_as_default=True,
    )

    result = default_embedder.resolve_query_embedder(
        session=db_session,
        collection_id=collection.collection_id,
        embedder_type=ImagePathEmbedder,
    )

    assert result is embedder
    # The query path never registers an extra model.
    linked = collection_embedding_model_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection.collection_id
    )
    assert linked == [model.embedding_model_id]


def test_resolve_query_embedder__no_default_model_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    registry = EmbedderRegistry()
    registry.register(embedder=RandomEmbedder(dimension=3))
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)

    with pytest.raises(NoDefaultEmbeddingModelError, match=r"no default embedding model"):
        default_embedder.resolve_query_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=ImagePathEmbedder,
        )
    # The query path never bootstraps a default model.
    linked = collection_embedding_model_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection.collection_id
    )
    assert linked == []


def test_resolve_query_embedder__no_embedder_for_space_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    # The registry has no embedder for the default model's space.
    registry = EmbedderRegistry()
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="random_model",
        embedding_dimension=3,
        set_as_default=True,
    )

    with pytest.raises(
        MissingCapabilityError,
        match=r"The embedding space 'random_model' has no ImagePathEmbedder.",
    ):
        default_embedder.resolve_query_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=ImagePathEmbedder,
        )


def test_resolve_query_embedder__remote_space_without_capability_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    mocker.patch.object(embedder_registry, "get_registry", return_value=EmbedderRegistry())
    _create_remote_default_model(session=db_session, collection_id=collection.collection_id)
    client = TestClient(server.create_app(embedder=_ServerTextEmbedder()), follow_redirects=False)
    mocker.patch.object(connection, "build_client", return_value=client)

    # The server is usable, but it embeds only text
    with pytest.raises(MissingCapabilityError):
        default_embedder.resolve_query_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=ImagePathEmbedder,
        )


def test_resolve_query_embedder__unusable_remote_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    mocker.patch.object(embedder_registry, "get_registry", return_value=EmbedderRegistry())
    _create_remote_default_model(session=db_session, collection_id=collection.collection_id)
    mocker.patch.object(
        embedder_config, "build_remote", side_effect=RemoteEmbedderUnreachableError("down")
    )

    with pytest.raises(RemoteEmbedderUnavailableError, match=r"http://embedder.test"):
        default_embedder.resolve_query_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=TextEmbedder,
        )


def test_resolve_query_embedder__dimension_mismatch_raises(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    # The embedder shares the space but produces a different dimension.
    registry = EmbedderRegistry()
    registry.register(embedder=RandomEmbedder(dimension=3))
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="random_model",
        embedding_dimension=8,
        set_as_default=True,
    )

    with pytest.raises(ValueError, match=r"does not match"):
        default_embedder.resolve_query_embedder(
            session=db_session,
            collection_id=collection.collection_id,
            embedder_type=ImagePathEmbedder,
        )


def test_resolve_query_embedder__builds_remote_from_stored_config(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    # Nothing is registered: the embedder is built from the configuration of the row.
    mocker.patch.object(embedder_registry, "get_registry", return_value=EmbedderRegistry())
    _create_remote_default_model(session=db_session, collection_id=collection.collection_id)
    client = TestClient(server.create_app(embedder=_ServerTextEmbedder()), follow_redirects=False)
    mocker.patch.object(connection, "build_client", return_value=client)

    embedder = default_embedder.resolve_query_embedder(
        session=db_session,
        collection_id=collection.collection_id,
        embedder_type=TextEmbedder,
    )

    assert embedder.embed_text(texts=["a query"]).embeddings.shape == (1, 2)


def _create_remote_default_model(session: Session, collection_id: UUID) -> None:
    model = create_embedding_model(
        session=session,
        collection_id=collection_id,
        embedding_model_name="acme/model@v1",
        embedding_dimension=2,
        set_as_default=True,
    )
    model.remote_embedder_url = "http://embedder.test"
    session.add(model)
    session.commit()


def _patch_builtin(mocker: MockerFixture, embedder: _CropEmbedder) -> None:
    """Make the embedder the built-in of its own space, and load no other built-in."""
    own_space_key = embedder.embedding_space_spec().space_key
    mocker.patch.object(
        embedder_registry,
        "_load_builtin_embedder",
        side_effect=lambda space_key: embedder if space_key == own_space_key else None,
    )


def _zeros(count: int, dimension: int) -> EmbeddingResult:
    return EmbeddingResult(
        embeddings=np.zeros((count, dimension), dtype=np.float32),
        kept_indices=list(range(count)),
    )
