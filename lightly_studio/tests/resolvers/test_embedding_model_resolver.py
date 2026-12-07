from __future__ import annotations

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.models.embedding_model import EmbeddingModelCreate
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    embedding_model_resolver,
)
from tests.helpers_resolvers import (
    create_collection,
    create_embedding_model,
)


def test_create_embedding_model(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="example_embedding_model",
    )
    assert embedding_model.name == "example_embedding_model"


def test_read_embedding_model(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    embedding_model = create_embedding_model(session=db_session, collection_id=collection_id)

    embedding_model_from_resolver = embedding_model_resolver.get_by_id(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id
    )
    assert embedding_model_from_resolver is not None
    assert embedding_model_from_resolver.embedding_model_id == embedding_model.embedding_model_id
    assert embedding_model_from_resolver.name == embedding_model.name


def test_get_by_name(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    embedding_model_1 = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="embedding_model_1",
    )
    create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="embedding_model_2",
    )

    embedding_model = embedding_model_resolver.get_by_name(
        session=db_session, name="embedding_model_1", dataset_id=collection.dataset_id
    )
    assert embedding_model is not None
    assert embedding_model.name == embedding_model_1.name

    embedding_model = embedding_model_resolver.get_by_name(
        session=db_session, name="embedding_model_3", dataset_id=collection.dataset_id
    )
    assert embedding_model is None


def test_get_by_name__scoped_by_dataset(db_session: Session) -> None:
    # Root collections each get their own dataset, so these models live in different datasets.
    collection_1 = create_collection(session=db_session, collection_name="collection_1")
    collection_2 = create_collection(session=db_session, collection_name="collection_2")

    # Create models with the same name in different datasets.
    model_1 = create_embedding_model(
        session=db_session,
        collection_id=collection_1.collection_id,
        embedding_model_name="shared_model",
    )
    model_2 = create_embedding_model(
        session=db_session,
        collection_id=collection_2.collection_id,
        embedding_model_name="shared_model",
    )

    # With dataset_id, returns the model owned by that dataset.
    result = embedding_model_resolver.get_by_name(
        session=db_session,
        name="shared_model",
        dataset_id=collection_1.dataset_id,
    )
    assert result is not None
    assert result.embedding_model_id == model_1.embedding_model_id
    assert result.name == "shared_model"

    result = embedding_model_resolver.get_by_name(
        session=db_session,
        name="shared_model",
        dataset_id=collection_2.dataset_id,
    )
    assert result is not None
    assert result.embedding_model_id == model_2.embedding_model_id
    assert result.name == "shared_model"

    # A dataset without a matching model returns None.
    collection_3 = create_collection(session=db_session, collection_name="collection_3")
    result_3 = embedding_model_resolver.get_by_name(
        session=db_session,
        name="shared_model",
        dataset_id=collection_3.dataset_id,
    )
    assert result_3 is None


def test_get_or_create__creates_new_model(db_session: Session) -> None:
    """get_or_create should insert a model when none exists for the name."""
    collection = create_collection(session=db_session)

    model_create = EmbeddingModelCreate(
        dataset_id=collection.dataset_id,
        name="Model Name",
        embedding_dimension=768,
    )
    created = embedding_model_resolver.get_or_create(
        session=db_session, embedding_model=model_create
    )

    assert created.name == "Model Name"
    assert created.embedding_dimension == 768
    assert created.dataset_id == collection.dataset_id


def test_get_or_create__without_commit(db_session: Session) -> None:
    collection = create_collection(session=db_session)

    created = embedding_model_resolver.get_or_create(
        session=db_session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id, name="my_model", embedding_dimension=3
        ),
        commit=False,
    )
    staged = embedding_model_resolver.get_by_name(
        session=db_session, dataset_id=collection.dataset_id, name="my_model"
    )
    assert staged is not None
    assert staged.embedding_model_id == created.embedding_model_id
    db_session.rollback()

    assert (
        embedding_model_resolver.get_by_name(
            session=db_session, dataset_id=collection.dataset_id, name="my_model"
        )
        is None
    )


def test_get_or_create__reuses_existing_model(db_session: Session) -> None:
    """get_or_create should return the existing model for a matching name."""
    collection = create_collection(session=db_session)
    existing = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="Model Name",
        embedding_dimension=32,
    )

    model_create = EmbeddingModelCreate(
        dataset_id=collection.dataset_id,
        name="Model Name",
        embedding_dimension=32,
    )

    reused = embedding_model_resolver.get_or_create(
        session=db_session, embedding_model=model_create
    )

    assert reused.embedding_model_id == existing.embedding_model_id
    model_ids = collection_embedding_model_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection.collection_id
    )
    assert len(model_ids) == 1


def test_get_or_create__conflicting_model_raises(db_session: Session) -> None:
    """Conflicting metadata for the same name should raise an error."""
    collection = create_collection(session=db_session)
    create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="Model Name",
        embedding_dimension=32,
    )

    conflicting_model_create = EmbeddingModelCreate(
        dataset_id=collection.dataset_id,
        name="Model Name",
        embedding_dimension=64,
    )

    with pytest.raises(
        ValueError, match=r"Embedding model 'Model Name' has dimension 32, not 64\."
    ):
        embedding_model_resolver.get_or_create(
            session=db_session, embedding_model=conflicting_model_create
        )


def test_get_or_create__same_name_different_datasets(db_session: Session) -> None:
    # Root collections each get their own dataset, so these models live in different datasets.
    collection_1 = create_collection(session=db_session, collection_name="collection_1")
    collection_2 = create_collection(session=db_session, collection_name="collection_2")

    model_create_1 = EmbeddingModelCreate(
        dataset_id=collection_1.dataset_id,
        name="Test Model",
        embedding_dimension=32,
    )
    model_1 = embedding_model_resolver.get_or_create(
        session=db_session, embedding_model=model_create_1
    )

    model_create_2 = EmbeddingModelCreate(
        dataset_id=collection_2.dataset_id,
        name="Test Model",
        embedding_dimension=32,
    )
    model_2 = embedding_model_resolver.get_or_create(
        session=db_session, embedding_model=model_create_2
    )

    # Should be different models
    assert model_1.embedding_model_id != model_2.embedding_model_id
    assert model_1.dataset_id == collection_1.dataset_id
    assert model_2.dataset_id == collection_2.dataset_id

    # Each dataset resolves the shared name to its own model, so the two are not merged.
    model_1_by_name = embedding_model_resolver.get_by_name(
        session=db_session,
        dataset_id=collection_1.dataset_id,
        name="Test Model",
    )
    model_2_by_name = embedding_model_resolver.get_by_name(
        session=db_session,
        dataset_id=collection_2.dataset_id,
        name="Test Model",
    )
    assert model_1_by_name is not None
    assert model_2_by_name is not None
    assert model_1_by_name.embedding_model_id == model_1.embedding_model_id
    assert model_2_by_name.embedding_model_id == model_2.embedding_model_id


def test_set_api_key(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    embedding_model = create_embedding_model(
        session=db_session, collection_id=collection.collection_id
    )

    updated = embedding_model_resolver.set_api_key(
        session=db_session,
        embedding_model_id=embedding_model.embedding_model_id,
        api_key="secret",
    )

    assert updated.api_key == "secret"
    stored = embedding_model_resolver.get_by_id(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id
    )
    assert stored is not None
    assert stored.api_key == "secret"


def test_set_api_key__replaces_existing_key(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    embedding_model = embedding_model_resolver.create(
        session=db_session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id,
            name="remote_model",
            embedding_dimension=128,
            api_key="old_secret",
        ),
    )

    updated = embedding_model_resolver.set_api_key(
        session=db_session,
        embedding_model_id=embedding_model.embedding_model_id,
        api_key="new_secret",
    )

    assert updated.api_key == "new_secret"


def test_set_api_key__clears_key(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    embedding_model = embedding_model_resolver.create(
        session=db_session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id,
            name="remote_model",
            embedding_dimension=128,
            api_key="secret",
        ),
    )

    updated = embedding_model_resolver.set_api_key(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id, api_key=None
    )

    assert updated.api_key is None


def test_set_api_key__unknown_model_raises(db_session: Session) -> None:
    unknown_id = uuid4()

    with pytest.raises(ValueError, match=f"Embedding model with id {unknown_id} not found."):
        embedding_model_resolver.set_api_key(
            session=db_session, embedding_model_id=unknown_id, api_key="secret"
        )


def test_set_remote_embedder(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    embedding_model = create_embedding_model(
        session=db_session, collection_id=collection.collection_id
    )

    embedding_model_resolver.set_remote_embedder(
        session=db_session,
        embedding_model_id=embedding_model.embedding_model_id,
        url="http://embedder.test",
        api_key="secret",
    )

    stored = embedding_model_resolver.get_by_id(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id
    )
    assert stored is not None
    assert stored.remote_embedder_url == "http://embedder.test"
    assert stored.api_key == "secret"


def test_set_remote_embedder__unknown_model_raises(db_session: Session) -> None:
    unknown_id = uuid4()

    with pytest.raises(ValueError, match=f"Embedding model with id {unknown_id} not found."):
        embedding_model_resolver.set_remote_embedder(
            session=db_session, embedding_model_id=unknown_id, url="http://x.test", api_key=None
        )


def test_get_all_by_dataset_id(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    other_collection = create_collection(session=db_session, collection_name="other")
    create_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_model_name="b"
    )
    create_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_model_name="a"
    )
    create_embedding_model(
        session=db_session, collection_id=other_collection.collection_id, embedding_model_name="c"
    )

    embedding_models = embedding_model_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )

    assert [embedding_model.name for embedding_model in embedding_models] == ["a", "b"]
