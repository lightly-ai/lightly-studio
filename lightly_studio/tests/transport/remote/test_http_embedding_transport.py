from __future__ import annotations

from uuid import uuid4

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from lightly_studio_serve import server
from lightly_studio_serve.embedder import TextEmbedder
from lightly_studio_serve.types import EmbeddingResult, EmbeddingSpaceSpec
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.embed import embedding_arrow
from lightly_studio.embed.remote import connection
from lightly_studio.embed.remote.errors import RemoteEmbedderError
from lightly_studio.errors import NotFoundError
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    embedding_model_resolver,
    sample_embedding_resolver,
)
from lightly_studio.transport.embedding_transport import EmbeddingTransport
from lightly_studio.transport.remote import http_embedding_transport, http_requests
from lightly_studio.transport.remote.http_embedding_transport import HttpEmbeddingTransport
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_images,
    create_samples_with_embeddings,
)


class _ServerTextEmbedder(TextEmbedder):
    """Server-side text embedder that returns an all-ones vector for every text."""

    def __init__(self, space_key: str, dimension: int) -> None:
        self._spec = EmbeddingSpaceSpec(space_key=space_key, dimension=dimension)

    def embedding_space_spec(self) -> EmbeddingSpaceSpec:
        return self._spec

    def embed_text(self, texts: list[str]) -> EmbeddingResult:
        embeddings = np.ones((len(texts), self._spec.dimension), dtype=np.float32)
        return EmbeddingResult(embeddings=embeddings, kept_indices=list(range(len(texts))))


class TestHttpEmbeddingTransport:
    def test_add__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(embedding_arrow, "MAX_SAMPLES_PER_STREAM", 2)
        collection_id = create_collection(session=db_session).collection_id
        images = create_images(
            db_session=db_session,
            collection_id=collection_id,
            images=[ImageStub(path="a.png"), ImageStub(path="b.png"), ImageStub(path="c.png")],
        )
        sample_ids = [image.sample_id for image in images]
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post_content")

        transport.add(
            collection_id=collection_id,
            embedding_model_name="my_model",
            sample_ids=sample_ids,
            embeddings=np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]),
        )

        model_id = collection_embedding_model_resolver.get_model_id_by_name(
            session=db_session, collection_id=collection_id, embedding_model_name="my_model"
        )
        rows = sample_embedding_resolver.get_by_sample_ids(
            session=db_session, sample_ids=sample_ids, embedding_model_id=model_id
        )
        assert [list(row.embedding) for row in rows] == [[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]
        assert post_spy.call_count == 2

    def test_add__not_valid(self, test_client: TestClient, mocker: MockerFixture) -> None:
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post_content")

        with pytest.raises(ValueError, match=r"NaN or infinite"):
            transport.add(
                collection_id=uuid4(),
                embedding_model_name="my_model",
                sample_ids=[uuid4()],
                embeddings=np.array([[np.nan, 1.0]]),
            )

        post_spy.assert_not_called()

    def test_add__duplicate_sample_id_in_other_request(
        self, test_client: TestClient, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(embedding_arrow, "MAX_SAMPLES_PER_STREAM", 2)
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post_content")
        sample_id = uuid4()

        with pytest.raises(ValueError, match=r"Each sample ID must be unique\."):
            transport.add(
                collection_id=uuid4(),
                embedding_model_name="my_model",
                sample_ids=[sample_id, uuid4(), sample_id],
                embeddings=np.ones((3, 2)),
            )

        post_spy.assert_not_called()

    def test_add__zero_vector(self, test_client: TestClient, mocker: MockerFixture) -> None:
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post_content")

        with pytest.raises(ValueError, match=r"must not be zero vectors"):
            transport.add(
                collection_id=uuid4(),
                embedding_model_name="my_model",
                sample_ids=[uuid4(), uuid4()],
                embeddings=np.array([[1.0, 0.0], [0.0, 0.0]]),
            )

        post_spy.assert_not_called()

    def test_add__no_samples(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post_content")

        transport.add(
            collection_id=collection_id,
            embedding_model_name="my_model",
            sample_ids=[],
            embeddings=np.empty((0, 0)),
        )

        post_spy.assert_not_called()

    def test_add__no_samples_unknown_collection(self, test_client: TestClient) -> None:
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)
        collection_id = uuid4()

        with pytest.raises(NotFoundError, match=rf"Collection with ID {collection_id} not found\."):
            transport.add(
                collection_id=collection_id,
                embedding_model_name="my_model",
                sample_ids=[],
                embeddings=np.empty((0, 0)),
            )

    def test_add__unknown_collection(self, test_client: TestClient) -> None:
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)

        with pytest.raises(httpx.HTTPStatusError, match=r"404"):
            transport.add(
                collection_id=uuid4(),
                embedding_model_name="my_model",
                sample_ids=[uuid4()],
                embeddings=np.ones((1, 2)),
            )

    def test_get(self, media_test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        embedding_model = create_embedding_model(
            session=db_session, collection_id=collection_id, embedding_dimension=2
        )
        images = create_samples_with_embeddings(
            session=db_session,
            collection_id=collection_id,
            embedding_model_id=embedding_model.embedding_model_id,
            images_and_embeddings=[
                (ImageStub(path="a.jpg"), [1.0, 0.0]),
                (ImageStub(path="b.jpg"), [0.0, 1.0]),
                (ImageStub(path="c.jpg"), [1.0, 1.0]),
            ],
        )
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=media_test_client)

        sample_ids, embeddings = transport.get(
            collection_id=collection_id,
            embedding_model_name=embedding_model.name,
            request=SampleQueryRequest(offset=1),
            limit=1,
        )

        assert sample_ids == [images[1].sample_id]
        assert embeddings.dtype == np.float32
        np.testing.assert_array_equal(embeddings, [[0.0, 1.0]])

    def test_get__unknown_model(self, media_test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=media_test_client)

        with pytest.raises(ValueError, match=r"`my_model` not found"):
            transport.get(
                collection_id=collection_id,
                embedding_model_name="my_model",
                request=SampleQueryRequest(),
                limit=None,
            )

    def test_get_by_sample_ids__not_implemented(self, test_client: TestClient) -> None:
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)

        with pytest.raises(NotImplementedError, match=r"not supported"):
            transport.get_by_sample_ids(
                collection_id=uuid4(), embedding_model_name=None, sample_ids=[uuid4()]
            )

    def test_register_remote_embedder(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection = create_collection(session=db_session)
        create_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="space_a",
            embedding_dimension=3,
        )
        embedder = _ServerTextEmbedder(space_key="space_a", dimension=3)
        mocker.patch.object(
            connection,
            "build_client",
            side_effect=lambda url: TestClient(
                server.create_app(embedder=embedder), base_url=url, follow_redirects=False
            ),
        )
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)

        transport.register_remote_embedder(
            dataset_id=collection.dataset_id, url="http://embedder.test", api_key="key"
        )

        db_session.expire_all()
        (embedding_model,) = embedding_model_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=collection.dataset_id
        )
        assert embedding_model.remote_embedder_url == "http://embedder.test"
        assert embedding_model.api_key == "key"

    def test_register_remote_embedder__rejected(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection = create_collection(session=db_session)
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)

        with pytest.raises(RemoteEmbedderError, match=r"not an http or https address"):
            transport.register_remote_embedder(
                dataset_id=collection.dataset_id, url="embedder.test", api_key=None
            )


@pytest.mark.parametrize(
    ("embedding_dimension", "samples_per_request"),
    [
        (2, 10_000),
        # 32 MiB / (40 + 4096 * 4) bytes
        (4096, 2043),
        # One sample is larger than 32 MiB.
        (10_000_000, 1),
    ],
)
def test_samples_per_request(embedding_dimension: int, samples_per_request: int) -> None:
    assert (
        http_embedding_transport._samples_per_request(embedding_dimension=embedding_dimension)
        == samples_per_request
    )
