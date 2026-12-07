"""Tests for embedding validation and persistence."""

from __future__ import annotations

import contextlib
import logging
from uuid import UUID, uuid4

import numpy as np
import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.database import db_manager
from lightly_studio.embed import embedder_registry, embedding_storage
from lightly_studio.embed.embedder_registry import EmbedderRegistry
from lightly_studio.embed.random_embedder import RandomEmbedder
from lightly_studio.errors import EmbeddingModelNotFoundError, NotFoundError
from lightly_studio.models.collection import CollectionTable
from lightly_studio.models.embedding_model import EmbeddingModelCreate
from lightly_studio.models.sample_embedding import SampleEmbeddingTable
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    embedding_model_resolver,
    sample_embedding_resolver,
)
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_image,
    create_images,
    create_sample_embedding,
)

_EMBEDDING_DIMENSION = 3


def test_store_embeddings__casts_and_batches_embeddings(
    db_session: Session,
    collection: CollectionTable,
    mocker: MockerFixture,
) -> None:
    """Storage casts float64 values and inserts them in bounded batches."""
    mocker.patch.object(embedding_storage, "EMBEDDING_INSERTION_BATCH_SIZE", 4)
    create_many_spy = mocker.spy(sample_embedding_resolver, "create_many")
    model_id = _create_model(session=db_session, collection=collection)
    # 10 samples with batch size 4 -> 3 batches of sizes 4, 4, and 2.
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub() for _ in range(10)],
    )
    sample_ids = [image.sample_id for image in images]
    embeddings = np.zeros((len(sample_ids), _EMBEDDING_DIMENSION), dtype=np.float64)

    embedding_storage.store_embeddings(
        session=db_session,
        model_id=model_id,
        sample_ids=sample_ids,
        embeddings=embeddings,  # type: ignore[arg-type]
        show_progress=False,
    )

    assert create_many_spy.call_count == 3
    stored_embeddings = db_session.exec(
        select(SampleEmbeddingTable).where(SampleEmbeddingTable.embedding_model_id == model_id)
    ).all()
    assert len(stored_embeddings) == len(sample_ids)
    assert all(embedding.embedding.dtype == np.float32 for embedding in stored_embeddings)


def test_store_embeddings__casts_float64_embeddings(
    db_session: Session,
    collection: CollectionTable,
) -> None:
    """Storage accepts and stores embeddings passed in as float64."""
    model_id = _create_model(session=db_session, collection=collection)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    sample_ids = [image.sample_id]
    embeddings = np.array([[0.1 * (i + 1) for i in range(_EMBEDDING_DIMENSION)]], dtype=np.float64)

    embedding_storage.store_embeddings(
        session=db_session,
        model_id=model_id,
        sample_ids=sample_ids,
        embeddings=embeddings,  # type: ignore[arg-type]
        show_progress=False,
    )

    stored_embeddings = db_session.exec(
        select(SampleEmbeddingTable).where(SampleEmbeddingTable.embedding_model_id == model_id)
    ).all()
    assert len(stored_embeddings) == 1
    assert len(stored_embeddings[0].embedding) == _EMBEDDING_DIMENSION


def test_store_embeddings__rejects_invalid_embeddings_before_write(
    db_session: Session,
    collection: CollectionTable,
) -> None:
    """Invalid embeddings raise before anything is written to the database."""
    model_id = _create_model(session=db_session, collection=collection)
    sample_ids = [uuid4()]
    embeddings = np.full((1, _EMBEDDING_DIMENSION), np.nan, dtype=np.float32)

    with pytest.raises(ValueError, match=r"NaN or infinite"):
        embedding_storage.store_embeddings(
            session=db_session,
            model_id=model_id,
            sample_ids=sample_ids,
            embeddings=embeddings,
            show_progress=False,
        )

    stored_embeddings = db_session.exec(
        select(SampleEmbeddingTable).where(SampleEmbeddingTable.embedding_model_id == model_id)
    ).all()
    assert len(stored_embeddings) == 0


def test_store_embeddings__wrong_dimension(
    db_session: Session,
    collection: CollectionTable,
) -> None:
    """A vector whose length does not match the model dimension raises a clear error."""
    model_id = _create_model(session=db_session, collection=collection)
    sample_ids = [uuid4()]
    wrong_dimension = _EMBEDDING_DIMENSION + 1
    embeddings = np.zeros((1, wrong_dimension), dtype=np.float32)

    with pytest.raises(ValueError, match=rf"Embedding dimension \({wrong_dimension}\)"):
        embedding_storage.store_embeddings(
            session=db_session,
            model_id=model_id,
            sample_ids=sample_ids,
            embeddings=embeddings,
            show_progress=False,
        )


def test_store_embeddings__unknown_model(db_session: Session) -> None:
    model_id = uuid4()

    with pytest.raises(ValueError, match=rf"No embedding model found with ID {model_id}"):
        embedding_storage.store_embeddings(
            session=db_session,
            model_id=model_id,
            sample_ids=[uuid4()],
            embeddings=np.zeros((1, _EMBEDDING_DIMENSION), dtype=np.float32),
            show_progress=False,
        )


def test_store_embeddings__empty_chunk_without_dimension(
    db_session: Session, collection: CollectionTable
) -> None:
    """An embedder that drops all items of a chunk returns an array of shape (0, 0)."""
    model_id = _create_model(session=db_session, collection=collection)

    embedding_storage.store_embeddings(
        session=db_session,
        model_id=model_id,
        sample_ids=[],
        embeddings=np.empty((0, 0), dtype=np.float32),
        show_progress=False,
    )

    stored_embeddings = db_session.exec(
        select(SampleEmbeddingTable).where(SampleEmbeddingTable.embedding_model_id == model_id)
    ).all()
    assert len(stored_embeddings) == 0


def test_add_embeddings(db_session: Session, collection: CollectionTable) -> None:
    default_model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="default_model",
        set_as_default=True,
    )
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )
    sample_ids = [image.sample_id for image in images]

    embedding_storage.add_embeddings(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        sample_ids=sample_ids,
        embeddings=np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]),
    )

    model = embedding_model_resolver.get_by_name(
        session=db_session, dataset_id=collection.dataset_id, name="my_model"
    )
    assert model is not None
    assert model.embedding_dimension == 3
    assert (
        collection_embedding_model_resolver.get_model_id_by_name(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
        )
        == model.embedding_model_id
    )
    assert (
        collection_embedding_model_resolver.get_default_by_collection_id(
            session=db_session, collection_id=collection.collection_id
        )
        == default_model.embedding_model_id
    )
    rows = sample_embedding_resolver.get_by_sample_ids(
        session=db_session, sample_ids=sample_ids, embedding_model_id=model.embedding_model_id
    )
    assert [list(row.embedding) for row in rows] == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]


def test_add_embeddings__existing_model(
    db_session: Session, collection: CollectionTable, caplog: pytest.LogCaptureFixture
) -> None:
    model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )
    create_sample_embedding(
        session=db_session,
        sample_id=images[0].sample_id,
        embedding_model_id=model.embedding_model_id,
        embedding=[5.0, 5.0],
    )

    with caplog.at_level(logging.WARNING):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[images[0].sample_id, images[1].sample_id],
            embeddings=np.array([[1.0, 2.0], [3.0, 4.0]]),
        )

    rows = sample_embedding_resolver.get_by_sample_ids(
        session=db_session,
        sample_ids=[images[0].sample_id, images[1].sample_id],
        embedding_model_id=model.embedding_model_id,
    )
    assert [list(row.embedding) for row in rows] == [[5.0, 5.0], [3.0, 4.0]]
    assert (
        "The embedding model 'my_model' already has an embedding for 1 of the samples."
        in caplog.text
    )


def test_add_embeddings__model_of_earlier_call(
    db_session: Session, collection: CollectionTable, caplog: pytest.LogCaptureFixture
) -> None:
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )

    with caplog.at_level(logging.WARNING):
        for image, embedding in zip(images, [[1.0, 2.0], [3.0, 4.0]]):
            embedding_storage.add_embeddings(
                session=db_session,
                collection_id=collection.collection_id,
                embedding_model_name="my_model",
                sample_ids=[image.sample_id],
                embeddings=np.array([embedding]),
            )

    model = embedding_model_resolver.get_by_name(
        session=db_session, dataset_id=collection.dataset_id, name="my_model"
    )
    assert model is not None
    rows = sample_embedding_resolver.get_by_sample_ids(
        session=db_session,
        sample_ids=[image.sample_id for image in images],
        embedding_model_id=model.embedding_model_id,
    )
    assert [list(row.embedding) for row in rows] == [[1.0, 2.0], [3.0, 4.0]]
    assert "already has an embedding" not in caplog.text


def test_add_embeddings__sample_ids_in_numpy_array(
    db_session: Session, collection: CollectionTable
) -> None:
    image = create_image(session=db_session, collection_id=collection.collection_id)

    embedding_storage.add_embeddings(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        sample_ids=np.array([image.sample_id]),  # type: ignore[arg-type]
        embeddings=np.array([[1.0, 2.0]]),
    )

    model = embedding_model_resolver.get_by_name(
        session=db_session, dataset_id=collection.dataset_id, name="my_model"
    )
    assert model is not None
    embedded_sample_ids = sample_embedding_resolver.get_embedded_sample_ids(
        session=db_session,
        sample_ids=[image.sample_id],
        embedding_model_id=model.embedding_model_id,
    )
    assert embedded_sample_ids == {image.sample_id}


@pytest.mark.parametrize("name", ["mobileclip_s0", "PE-Core-T16-384"])
def test_add_embeddings__builtin_model_name(
    db_session: Session, collection: CollectionTable, name: str
) -> None:
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(
        ValueError, match=rf"An embedder computes the embeddings of the embedding model '{name}'\."
    ):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name=name,
            sample_ids=[image.sample_id],
            embeddings=np.ones((1, 3)),
        )

    _assert_no_model(session=db_session, collection=collection, name=name)
    _assert_no_link(session=db_session, collection_id=collection.collection_id)


def test_add_embeddings__registered_embedder_space(
    db_session: Session, collection: CollectionTable, mocker: MockerFixture
) -> None:
    registry = EmbedderRegistry()
    registry.register(embedder=RandomEmbedder(dimension=3))
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(ValueError, match=r"'random_model'"):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="random_model",
            sample_ids=[image.sample_id],
            embeddings=np.ones((1, 3)),
        )

    _assert_no_model(session=db_session, collection=collection, name="random_model")


def test_add_embeddings__model_with_remote_embedder(
    db_session: Session, collection: CollectionTable
) -> None:
    model = embedding_model_resolver.create(
        session=db_session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id, name="remote_space", embedding_dimension=3
        ),
    )
    embedding_model_resolver.set_remote_embedder(
        session=db_session,
        embedding_model_id=model.embedding_model_id,
        url="http://localhost:8001",
        api_key=None,
    )
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(ValueError, match=r"'remote_space'"):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="remote_space",
            sample_ids=[image.sample_id],
            embeddings=np.ones((1, 3)),
        )

    _assert_no_link(session=db_session, collection_id=collection.collection_id)
    assert (
        sample_embedding_resolver.get_embedded_sample_ids(
            session=db_session,
            sample_ids=[image.sample_id],
            embedding_model_id=model.embedding_model_id,
        )
        == set()
    )


def test_add_embeddings__default_model_of_collection(
    db_session: Session, collection: CollectionTable
) -> None:
    """A custom embedder that the process did not register leaves its model as the default."""
    model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="custom_space",
        embedding_dimension=3,
        set_as_default=True,
    )
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(ValueError, match=r"'custom_space'"):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="custom_space",
            sample_ids=[image.sample_id],
            embeddings=np.ones((1, 3)),
        )

    assert (
        sample_embedding_resolver.get_embedded_sample_ids(
            session=db_session,
            sample_ids=[image.sample_id],
            embedding_model_id=model.embedding_model_id,
        )
        == set()
    )


def test_add_embeddings__existing_model_other_dimension(
    db_session: Session, collection: CollectionTable
) -> None:
    embedding_model_resolver.create(
        session=db_session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id, name="my_model", embedding_dimension=2
        ),
    )
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(ValueError, match=r"Embedding model 'my_model' has dimension 2, not 3\."):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id],
            embeddings=np.ones((1, 3)),
        )

    assert (
        collection_embedding_model_resolver.get_all_by_collection_id(
            session=db_session, collection_id=collection.collection_id
        )
        == []
    )


def test_add_embeddings__invalid_embeddings(
    db_session: Session, collection: CollectionTable
) -> None:
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(ValueError, match=r"NaN or infinite"):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id],
            embeddings=np.full((1, 3), np.nan),
        )

    _assert_no_model(session=db_session, collection=collection, name="my_model")


def test_add_embeddings__zero_vector(db_session: Session, collection: CollectionTable) -> None:
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )

    with pytest.raises(ValueError, match=r"zero vectors, got 1\. The first is in row 1\."):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id for image in images],
            embeddings=np.array([[1.0, 0.0], [0.0, 0.0]]),
        )

    _assert_no_model(session=db_session, collection=collection, name="my_model")


def test_add_embeddings__store_fails(
    db_session: Session, collection: CollectionTable, mocker: MockerFixture
) -> None:
    mocker.patch.object(
        embedding_storage, "store_embeddings", side_effect=RuntimeError("store failed")
    )
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(RuntimeError, match=r"store failed"):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id],
            embeddings=np.ones((1, 3)),
        )

    _assert_no_model(session=db_session, collection=collection, name="my_model")
    _assert_no_link(session=db_session, collection_id=collection.collection_id)


@pytest.mark.parametrize("embedding_dimension", [0, 3])
def test_add_embeddings__no_samples(
    db_session: Session, collection: CollectionTable, embedding_dimension: int
) -> None:
    embedding_storage.add_embeddings(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        sample_ids=[],
        embeddings=np.zeros((0, embedding_dimension)),
    )

    _assert_no_model(session=db_session, collection=collection, name="my_model")


@pytest.mark.parametrize("sample_count", [0, 1])
def test_add_embeddings__unknown_collection(db_session: Session, sample_count: int) -> None:
    collection_id = uuid4()

    with pytest.raises(NotFoundError, match=rf"Collection with ID {collection_id} not found\."):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection_id,
            embedding_model_name="my_model",
            sample_ids=[uuid4() for _ in range(sample_count)],
            embeddings=np.ones((sample_count, 3)),
        )


def test_add_embeddings__sample_in_other_collection(
    db_session: Session, collection: CollectionTable
) -> None:
    other_collection = create_collection(session=db_session, collection_name="other")
    image = create_image(session=db_session, collection_id=other_collection.collection_id)

    with pytest.raises(
        ValueError,
        match=rf"Samples that do not exist or are not in collection {collection.collection_id} "
        rf"\(1\): {image.sample_id}\.",
    ):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id],
            embeddings=np.ones((1, 3)),
        )

    _assert_no_model(session=db_session, collection=collection, name="my_model")


def test_add_embeddings__unknown_samples(
    db_session: Session, collection: CollectionTable, mocker: MockerFixture
) -> None:
    mocker.patch.object(embedding_storage, "_MAX_SAMPLE_IDS_IN_ERROR", 2)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    unknown_ids = [uuid4(), uuid4(), uuid4()]

    with pytest.raises(
        ValueError,
        match=rf"in collection {collection.collection_id} \(3\): "
        rf"{unknown_ids[0]}, {unknown_ids[1]}\.$",
    ):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id, *unknown_ids],
            embeddings=np.ones((4, 3)),
        )

    _assert_no_model(session=db_session, collection=collection, name="my_model")


def test_add_embeddings__duplicate_sample_id(
    db_session: Session, collection: CollectionTable
) -> None:
    image = create_image(session=db_session, collection_id=collection.collection_id)

    with pytest.raises(ValueError, match=r"Each sample ID must be unique\."):
        embedding_storage.add_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id, image.sample_id],
            embeddings=np.zeros((2, 3)),
        )

    _assert_no_model(session=db_session, collection=collection, name="my_model")


def test_get_embedding_model(db_session: Session, collection: CollectionTable) -> None:
    model = create_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_model_name="my_model"
    )

    found = embedding_storage.get_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_model_name="my_model"
    )

    assert found.embedding_model_id == model.embedding_model_id


def test_get_embedding_model__default(db_session: Session, collection: CollectionTable) -> None:
    create_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_model_name="other"
    )
    default_model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="default_model",
        set_as_default=True,
    )

    found = embedding_storage.get_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_model_name=None
    )

    assert found.embedding_model_id == default_model.embedding_model_id


def test_get_embedding_model__unknown_name(
    db_session: Session, collection: CollectionTable
) -> None:
    with pytest.raises(EmbeddingModelNotFoundError, match=r"`my_model` not found"):
        embedding_storage.get_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
        )


def test_get_embeddings(db_session: Session, collection: CollectionTable) -> None:
    model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png"), ImageStub(path="c.png")],
    )
    for image, embedding in [(images[0], [1.0, 0.0]), (images[2], [0.0, 1.0])]:
        create_sample_embedding(
            session=db_session,
            sample_id=image.sample_id,
            embedding_model_id=model.embedding_model_id,
            embedding=embedding,
        )

    sample_ids, embeddings = embedding_storage.get_embeddings(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        sample_ids=[images[2].sample_id, images[1].sample_id, images[0].sample_id],
    )

    # The second image has no embedding.
    assert sample_ids == [images[2].sample_id, images[0].sample_id]
    assert embeddings.dtype == np.float32
    np.testing.assert_array_equal(embeddings, [[0.0, 1.0], [1.0, 0.0]])


def test_get_embeddings__stored_embedding_of_other_dimension(
    db_session: Session, collection: CollectionTable
) -> None:
    model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )
    for image, embedding in [(images[0], [1.0, 0.0]), (images[1], [1.0, 0.0, 0.0])]:
        create_sample_embedding(
            session=db_session,
            sample_id=image.sample_id,
            embedding_model_id=model.embedding_model_id,
            embedding=embedding,
        )

    with pytest.raises(
        ValueError,
        match=r"A stored embedding of the embedding model 'my_model' does not have the "
        r"dimension 2 of the model\.",
    ):
        embedding_storage.get_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            sample_ids=[image.sample_id for image in images],
        )


def test_get_embeddings__no_embeddings(db_session: Session, collection: CollectionTable) -> None:
    create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    image = create_image(session=db_session, collection_id=collection.collection_id)

    sample_ids, embeddings = embedding_storage.get_embeddings(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        sample_ids=[image.sample_id],
    )

    assert sample_ids == []
    assert embeddings.shape == (0, 2)
    assert embeddings.dtype == np.float32


def test_iter_embeddings__in_batches(
    db_session: Session, collection: CollectionTable, mocker: MockerFixture
) -> None:
    mocker.patch.object(db_manager, "session", return_value=contextlib.nullcontext(db_session))
    mocker.patch.object(embedding_storage, "EMBEDDING_READ_BATCH_SIZE", 2)
    model = create_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_dimension=1
    )
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path=f"{index}.png") for index in range(5)],
    )
    # The images 2 and 3 have no embedding, so the second batch is empty.
    for index in [0, 1, 4]:
        create_sample_embedding(
            session=db_session,
            sample_id=images[index].sample_id,
            embedding_model_id=model.embedding_model_id,
            embedding=[float(index)],
        )

    batches = list(
        embedding_storage.iter_embeddings(
            embedding_model_id=model.embedding_model_id,
            embedding_model_name=model.name,
            embedding_dimension=1,
            sample_ids=[image.sample_id for image in images],
        )
    )

    assert [batch_sample_ids for batch_sample_ids, _ in batches] == [
        [images[0].sample_id, images[1].sample_id],
        [images[4].sample_id],
    ]
    assert [batch_embeddings.tolist() for _, batch_embeddings in batches] == [
        [[0.0], [1.0]],
        [[4.0]],
    ]


def test_iter_embeddings__stored_embedding_of_other_dimension(
    db_session: Session, collection: CollectionTable, mocker: MockerFixture
) -> None:
    mocker.patch.object(db_manager, "session", return_value=contextlib.nullcontext(db_session))
    model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    image = create_image(session=db_session, collection_id=collection.collection_id)
    create_sample_embedding(
        session=db_session,
        sample_id=image.sample_id,
        embedding_model_id=model.embedding_model_id,
        embedding=[1.0, 0.0, 0.0],
    )

    with pytest.raises(ValueError, match=r"does not have the dimension 2 of the model\."):
        list(
            embedding_storage.iter_embeddings(
                embedding_model_id=model.embedding_model_id,
                embedding_model_name="my_model",
                embedding_dimension=2,
                sample_ids=[image.sample_id],
            )
        )


def _create_model(session: Session, collection: CollectionTable) -> UUID:
    model = create_embedding_model(
        session=session,
        collection_id=collection.collection_id,
        embedding_dimension=_EMBEDDING_DIMENSION,
    )
    return model.embedding_model_id


def _assert_no_model(session: Session, collection: CollectionTable, name: str) -> None:
    assert (
        embedding_model_resolver.get_by_name(
            session=session, dataset_id=collection.dataset_id, name=name
        )
        is None
    )


def _assert_no_link(session: Session, collection_id: UUID) -> None:
    assert (
        collection_embedding_model_resolver.get_all_by_collection_id(
            session=session, collection_id=collection_id
        )
        == []
    )
