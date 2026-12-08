from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_ACCEPTED,
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
)
from lightly_studio.jobs import job_runner
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection, create_embedding_model, create_tag


def test_v1_compute_typicality(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_embedding_model(
        session=db_session, collection_id=collection_id, embedding_model_name="my_model"
    )
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/metadata:computeTypicality",
        json={"embedding_model_name": "my_model"},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="compute_typicality",
        job_input={
            "embedding_model_name": "my_model",
            "metadata_name": "typicality",
            "collection_id": str(collection_id),
        },
    )


def test_v1_compute_typicality__unknown_embedding_model(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/metadata:computeTypicality",
        json={"embedding_model_name": "unknown"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Embedding model with name `unknown` not found."}
    runner.submit.assert_not_called()


def test_v1_compute_typicality__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/metadata:computeTypicality", json={}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'metadata.write' is not allowed."}


def test_v1_compute_similarity(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_embedding_model(session=db_session, collection_id=collection_id, set_as_default=True)
    create_tag(session=db_session, collection_id=collection_id, tag_name="query")
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/metadata:computeSimilarity",
        json={"query_tag_name": "query"},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="compute_similarity",
        job_input={
            "query_tag_name": "query",
            "embedding_model_name": None,
            "metadata_name": None,
            "collection_id": str(collection_id),
        },
    )


def test_v1_compute_similarity__unknown_tag(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_embedding_model(session=db_session, collection_id=collection_id, set_as_default=True)
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/metadata:computeSimilarity",
        json={"query_tag_name": "unknown"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Query tag not found"}
    runner.submit.assert_not_called()


def test_v1_compute_similarity__unknown_embedding_model(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_tag(session=db_session, collection_id=collection_id, tag_name="query")
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/metadata:computeSimilarity",
        json={"query_tag_name": "query", "embedding_model_name": "unknown"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Embedding model with name `unknown` not found."}
    runner.submit.assert_not_called()


def test_v1_compute_similarity__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/metadata:computeSimilarity",
        json={"query_tag_name": "query"},
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'metadata.write' is not allowed."}
