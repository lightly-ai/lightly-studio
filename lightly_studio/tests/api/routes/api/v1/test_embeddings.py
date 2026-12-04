from __future__ import annotations

import io
from uuid import uuid4

import numpy as np
import pyarrow as pa
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.database import db_manager
from lightly_studio.embed import embedding_arrow, embedding_storage
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import collection_embedding_model_resolver, sample_embedding_resolver
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_image,
    create_samples_with_embeddings,
)

_HEADERS = {"Content-Type": embedding_arrow.MEDIA_TYPE}


def test_v1_add_embeddings(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    content = embedding_arrow.write_stream(
        sample_ids=[image.sample_id], embeddings=np.array([[1.0, 2.0]], dtype=np.float32)
    )

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings",
        params={"embedding_model_name": "my_model", "embedding_dimension": 2},
        content=content,
        headers=_HEADERS,
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    model_id = collection_embedding_model_resolver.get_model_id_by_name(
        session=db_session, collection_id=collection_id, embedding_model_name="my_model"
    )
    rows = sample_embedding_resolver.get_by_sample_ids(
        session=db_session, sample_ids=[image.sample_id], embedding_model_id=model_id
    )
    assert [list(row.embedding) for row in rows] == [[1.0, 2.0]]


def test_v1_add_embeddings__other_dimension(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="my_model",
        embedding_dimension=3,
    )
    content = embedding_arrow.write_stream(
        sample_ids=[image.sample_id], embeddings=np.array([[1.0, 2.0]], dtype=np.float32)
    )

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings",
        params={"embedding_model_name": "my_model", "embedding_dimension": 2},
        content=content,
        headers=_HEADERS,
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Embedding model 'my_model' has dimension 3, not 2."}


def test_v1_add_embeddings__dimension_not_in_stream(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    content = embedding_arrow.write_stream(
        sample_ids=[image.sample_id], embeddings=np.array([[1.0, 2.0]], dtype=np.float32)
    )

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings",
        params={"embedding_model_name": "my_model", "embedding_dimension": 3},
        content=content,
        headers=_HEADERS,
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "fixed-size list of 3 float32 values" in response.json()["error"]


@pytest.mark.parametrize("truncated", [False, True])
def test_v1_add_embeddings__not_arrow(
    test_client: TestClient, db_session: Session, truncated: bool
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    stream = embedding_arrow.write_stream(
        sample_ids=[uuid4()], embeddings=np.array([[1.0, 2.0]], dtype=np.float32)
    )

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings",
        params={"embedding_model_name": "my_model", "embedding_dimension": 2},
        content=stream[:-10] if truncated else b"not arrow",
        headers=_HEADERS,
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "The body is not a valid Arrow stream."}


@pytest.mark.parametrize("sample_count", [0, 1])
def test_v1_add_embeddings__unknown_collection(test_client: TestClient, sample_count: int) -> None:
    content = embedding_arrow.write_stream(
        sample_ids=[uuid4() for _ in range(sample_count)],
        embeddings=np.ones((sample_count, 2), dtype=np.float32),
    )

    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/embeddings",
        params={"embedding_model_name": "my_model", "embedding_dimension": 2},
        content=content,
        headers=_HEADERS,
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_add_embeddings__unknown_collection_and_bad_body(test_client: TestClient) -> None:
    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/embeddings",
        params={"embedding_model_name": "my_model", "embedding_dimension": 2},
        content=b"not arrow",
        headers=_HEADERS,
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


@pytest.mark.parametrize("embedding_dimension", [0, 16_001, 2**31])
def test_v1_add_embeddings__dimension_out_of_range(
    test_client: TestClient, embedding_dimension: int
) -> None:
    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/embeddings",
        params={"embedding_model_name": "my_model", "embedding_dimension": embedding_dimension},
        content=b"",
        headers=_HEADERS,
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_query_embeddings(
    media_test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    mocker.patch.object(embedding_storage, "EMBEDDING_READ_BATCH_SIZE", 1)
    collection_id = create_collection(session=db_session).collection_id
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    images = create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=[
            (ImageStub(path="a.jpg", width=10), [1.0, 0.0]),
            (ImageStub(path="b.jpg", width=20), [0.0, 1.0]),
            (ImageStub(path="c.jpg", width=30), [1.0, 1.0]),
        ],
    )
    narrower_than_25 = {
        "type": "integer_expr",
        "field": {"table": "image", "name": "width"},
        "operator": "<",
        "value": 25,
    }

    session_spy = mocker.spy(db_manager, "session")

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings:query",
        json={
            "request": {"query_expr": {"match_expr": narrower_than_25}},
            "limit": None,
            "embedding_model_name": "my_model",
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.headers["content-type"] == "application/vnd.apache.arrow.stream"
    # The batch size is 1, so each sample is one record batch.
    assert len(pa.ipc.open_stream(response.content).read_all().to_batches()) == 2
    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(response.content))
    assert sample_ids == [images[0].sample_id, images[1].sample_id]
    np.testing.assert_array_equal(embeddings, [[1.0, 0.0], [0.0, 1.0]])
    # One session for the query and one for each batch, none open during the download.
    assert session_spy.call_count == 3


def test_v1_query_embeddings__unknown_model(
    media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings:query",
        json={"request": {}, "embedding_model_name": "my_model"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Embedding model with name `my_model` not found."}


def test_v1_query_embeddings__not_image_collection(
    media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings:query", json={"request": {}}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "The embedding query supports only image collections."}


def test_v1_query_embeddings__unknown_collection(test_client: TestClient) -> None:
    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/embeddings:query", json={"request": {}}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
