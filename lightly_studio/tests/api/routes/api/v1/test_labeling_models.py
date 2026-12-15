from __future__ import annotations

from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
)
from lightly_studio.assisted_labeling import labeling_model_registry, remote_runner_cache
from lightly_studio.assisted_labeling.labeling_model_registry import LabelingModelRegistry
from lightly_studio.assisted_labeling.remote_runner_cache import RemoteRunnerCache
from lightly_studio.embed.remote import connection
from lightly_studio.resolvers import labeling_model_resolver
from tests.api.dependencies import helpers
from tests.assisted_labeling import helpers as assisted_labeling_helpers
from tests.assisted_labeling.helpers import StubLabelingModel
from tests.helpers_resolvers import create_collection

URL = "https://labeling.test"


def test_v1_register_remote_labeling_model(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    assisted_labeling_helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="car-detector"), api_key="secret"
    )

    response = test_client.post(
        _path(dataset_id=collection.dataset_id), json={"url": URL, "api_key": "secret"}
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    (saved,) = labeling_model_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=collection.dataset_id
    )
    assert (saved.model_id, saved.url, saved.api_key) == ("car-detector", URL, "secret")


def test_v1_register_remote_labeling_model__gui_uses_new_server(
    media_test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    mocker.patch.object(labeling_model_registry, "_registry", LabelingModelRegistry())
    mocker.patch.object(remote_runner_cache, "_cache", RemoteRunnerCache())
    collection = create_collection(session=db_session)
    params = {"collection_id": str(collection.collection_id)}
    assisted_labeling_helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="m", class_names=["car"]), api_key=None
    )
    first_post = media_test_client.post(_path(dataset_id=collection.dataset_id), json={"url": URL})
    assert first_post.status_code == HTTP_STATUS_NO_CONTENT
    # The GUI caches a runner of the first server.
    first_get = media_test_client.get("/api/annotate/models", params=params)
    assert first_get.json()["models"][0]["class_names"] == ["car"]
    assisted_labeling_helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="m", class_names=["bus"]), api_key=None
    )

    second_post = media_test_client.post(
        _path(dataset_id=collection.dataset_id), json={"url": "https://other.test"}
    )
    response = media_test_client.get("/api/annotate/models", params=params)

    assert second_post.status_code == HTTP_STATUS_NO_CONTENT
    assert response.json()["models"] == [
        {"id": "m", "task": "object_detection", "class_names": ["bus"]}
    ]


def test_v1_register_remote_labeling_model__unreachable_url(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    mocker.patch.object(
        connection,
        "build_client",
        side_effect=lambda url: httpx.Client(
            base_url=url, transport=httpx.MockTransport(_refuse_connection)
        ),
    )

    response = test_client.post(_path(dataset_id=collection.dataset_id), json={"url": URL})

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "The labeling server gives no answer: ConnectError."}
    assert (
        labeling_model_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=collection.dataset_id
        )
        == []
    )


def test_v1_register_remote_labeling_model__model_id_too_long(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    assisted_labeling_helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="m" * 201), api_key=None
    )

    response = test_client.post(_path(dataset_id=collection.dataset_id), json={"url": URL})

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "201 characters" in response.json()["error"]
    assert (
        labeling_model_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=collection.dataset_id
        )
        == []
    )


def test_v1_register_remote_labeling_model__dataset_not_found(
    test_client: TestClient, mocker: MockerFixture
) -> None:
    build_client = mocker.patch.object(connection, "build_client")

    response = test_client.post(_path(dataset_id=UUID(int=1)), json={"url": URL})

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    build_client.assert_not_called()


@pytest.mark.usefixtures("db_session")
def test_v1_register_remote_labeling_model__forbidden(
    test_client: TestClient, mocker: MockerFixture
) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy
    build_client = mocker.patch.object(connection, "build_client")

    response = test_client.post(_path(dataset_id=UUID(int=1)), json={"url": URL})

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    build_client.assert_not_called()


def _path(dataset_id: UUID) -> str:
    return f"/api/v1/datasets/{dataset_id}/labeling_models:registerRemote"


def _refuse_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)
