from __future__ import annotations

from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.resolvers import collection_embedding_model_resolver, sample_embedding_resolver
from lightly_studio.transport.embedding_transport import EmbeddingTransport
from lightly_studio.transport.remote import http_embedding_transport, http_requests
from lightly_studio.transport.remote.http_embedding_transport import HttpEmbeddingTransport
from tests.helpers_resolvers import ImageStub, create_collection, create_images


class TestHttpEmbeddingTransport:
    def test_add__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_embedding_transport, "_MAX_SAMPLES_PER_REQUEST", 2)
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
        mocker.patch.object(http_embedding_transport, "_MAX_SAMPLES_PER_REQUEST", 2)
        transport: EmbeddingTransport = HttpEmbeddingTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post_content")
        sample_id = uuid4()

        with pytest.raises(ValueError, match=r"Each sample ID must be unique\."):
            transport.add(
                collection_id=uuid4(),
                embedding_model_name="my_model",
                sample_ids=[sample_id, uuid4(), sample_id],
                embeddings=np.zeros((3, 2)),
            )

        post_spy.assert_not_called()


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
