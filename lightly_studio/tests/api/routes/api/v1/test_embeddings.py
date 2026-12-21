from __future__ import annotations

import io
import time
from uuid import UUID, uuid4

import httpx
import numpy as np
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
from lightly_studio.embed import embedding_arrow
from lightly_studio.embed.remote import connection
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    embedding_model_resolver,
    sample_embedding_resolver,
)
from tests.embed.remote import served_embedder
from tests.embed.remote.served_embedder import ServerTextEmbedder
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_groups,
    create_image,
    create_sample_embedding,
    create_samples_with_embeddings,
)
from tests.resolvers.video.helpers import VideoStub, create_video

_HEADERS = {"Content-Type": embedding_arrow.MEDIA_TYPE}
_EMBEDDER_URL = "http://embedder.test"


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


def test_v1_query_embeddings(media_test_client: TestClient, db_session: Session) -> None:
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
            (ImageStub(path="a.jpg"), [1.0, 0.0]),
            (ImageStub(path="b.jpg"), [0.0, 1.0]),
        ],
    )

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings:query",
        json={"request": {}, "limit": 1, "embedding_model_name": "my_model"},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.headers["content-type"] == "application/vnd.apache.arrow.stream"
    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(response.content))
    assert sample_ids == [images[0].sample_id]
    np.testing.assert_array_equal(embeddings, [[1.0, 0.0]])


def test_v1_query_embeddings__videos(media_test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    videos = [
        create_video(
            session=db_session, collection_id=collection_id, video=VideoStub(path=p, width=w)
        )
        for p, w in [("/a.mp4", 100), ("/b.mp4", 300)]
    ]
    for video, embedding in zip(videos, [[1.0, 0.0], [0.0, 1.0]]):
        create_sample_embedding(
            session=db_session,
            sample_id=video.sample_id,
            embedding_model_id=embedding_model.embedding_model_id,
            embedding=embedding,
        )
    wider_than_200 = {
        "type": "integer_expr",
        "field": {"table": "video", "name": "width"},
        "operator": ">",
        "value": 200,
    }

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings:query",
        json={
            "request": {"query_expr": {"match_expr": wider_than_200}},
            "embedding_model_name": "my_model",
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(response.content))
    assert sample_ids == [videos[1].sample_id]
    np.testing.assert_array_equal(embeddings, [[0.0, 1.0]])


def test_v1_query_embeddings__groups(media_test_client: TestClient, db_session: Session) -> None:
    collection_id, group_ids = create_groups(session=db_session, count=1)
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    create_sample_embedding(
        session=db_session,
        sample_id=group_ids[0],
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=[1.0, 0.0],
    )

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings:query",
        json={"request": {}, "embedding_model_name": "my_model"},
    )

    assert response.status_code == HTTP_STATUS_OK
    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(response.content))
    assert sample_ids == group_ids
    np.testing.assert_array_equal(embeddings, [[1.0, 0.0]])


def test_v1_query_embeddings__unsupported_sample_type(
    media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id
    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/embeddings:query", json={"request": {}}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": "The sample query does not support samples of type annotation."
    }


def test_v1_query_embeddings__unknown_collection(media_test_client: TestClient) -> None:
    response = media_test_client.post(
        f"/api/v1/collections/{uuid4()}/embeddings:query", json={"request": {}}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_register_remote_embedder(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="space_a",
        embedding_dimension=3,
    )
    served_embedder.serve(
        embedder=ServerTextEmbedder(space_key="space_a", dimension=3), mocker=mocker
    )

    response = test_client.post(
        f"/api/v1/datasets/{collection.dataset_id}/embedding_models:registerRemote",
        json={"url": _EMBEDDER_URL, "api_key": "key"},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    db_session.expire_all()
    stored = embedding_model_resolver.get_by_id(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id
    )
    assert stored is not None
    assert stored.remote_embedder_url == _EMBEDDER_URL
    assert stored.api_key == "key"


def test_v1_register_remote_embedder__unreachable(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    mocker.patch.object(time, "sleep")
    collection = create_collection(session=db_session)
    embedding_model = create_embedding_model(
        session=db_session, collection_id=collection.collection_id, embedding_model_name="space_a"
    )

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    mocker.patch.object(
        connection,
        "build_client",
        side_effect=lambda url: httpx.Client(transport=httpx.MockTransport(refuse), base_url=url),
    )

    response = test_client.post(
        f"/api/v1/datasets/{collection.dataset_id}/embedding_models:registerRemote",
        json={"url": _EMBEDDER_URL},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "did not answer" in response.json()["error"]
    _assert_no_remote_embedder(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id
    )


def test_v1_register_remote_embedder__unknown_space(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="space_a",
        embedding_dimension=3,
    )
    served_embedder.serve(
        embedder=ServerTextEmbedder(space_key="space_b", dimension=3), mocker=mocker
    )

    response = test_client.post(
        f"/api/v1/datasets/{collection.dataset_id}/embedding_models:registerRemote",
        json={"url": _EMBEDDER_URL},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json()["error"] == (
        "The embedding server produces space 'space_b', which the dataset does not hold. "
        "Known spaces: ['space_a']."
    )
    _assert_no_remote_embedder(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id
    )


def test_v1_register_remote_embedder__dimension_mismatch(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="space_a",
        embedding_dimension=3,
    )
    served_embedder.serve(
        embedder=ServerTextEmbedder(space_key="space_a", dimension=4), mocker=mocker
    )

    response = test_client.post(
        f"/api/v1/datasets/{collection.dataset_id}/embedding_models:registerRemote",
        json={"url": _EMBEDDER_URL},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "'space_a' with dimension 4" in response.json()["error"]
    _assert_no_remote_embedder(
        session=db_session, embedding_model_id=embedding_model.embedding_model_id
    )


def test_v1_register_remote_embedder__unknown_dataset(test_client: TestClient) -> None:
    response = test_client.post(
        f"/api/v1/datasets/{uuid4()}/embedding_models:registerRemote",
        json={"url": _EMBEDDER_URL},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def _assert_no_remote_embedder(session: Session, embedding_model_id: UUID) -> None:
    session.expire_all()
    embedding_model = embedding_model_resolver.get_by_id(
        session=session, embedding_model_id=embedding_model_id
    )
    assert embedding_model is not None
    assert embedding_model.remote_embedder_url is None
    assert embedding_model.api_key is None
