from __future__ import annotations

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action, AllowAll
from lightly_studio.api.routes.api import exceptions
from lightly_studio.api.routes.api.status import HTTP_STATUS_FORBIDDEN, HTTP_STATUS_OK
from tests.api.dependencies import helpers


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()
    exceptions.register_exception_handlers(app=app)

    @app.delete(
        "/dataset",
        dependencies=[Depends(authorization.require(action=Action.DATASET_DELETE))],
    )
    def _delete_dataset() -> dict[str, str]:
        return {"status": "deleted"}

    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def test_get_policy() -> None:
    assert isinstance(authorization.get_policy(), AllowAll)


def test_require(client: TestClient) -> None:
    response = client.delete("/dataset")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"status": "deleted"}


def test_require__override_denies(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = client.delete("/dataset")

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'dataset.delete' is not allowed."}


def test_routes_without_action() -> None:
    app = FastAPI()

    @app.delete(
        "/dataset",
        dependencies=[Depends(authorization.require(action=Action.DATASET_DELETE))],
    )
    def _delete_dataset() -> None:
        pass

    @app.get("/dataset")
    def _get_dataset() -> None:
        pass

    @app.post("/dataset")
    def _create_dataset() -> None:
        pass

    assert authorization.routes_without_action(app=app, open_routes={("GET", "/dataset")}) == {
        "POST /dataset"
    }


def test_routes_without_action__nested_require() -> None:
    app = FastAPI()

    def _check(_: None = Depends(authorization.require(action=Action.TAG_WRITE))) -> None:
        pass

    @app.post("/tags", dependencies=[Depends(_check)])
    def _create_tag() -> None:
        pass

    assert authorization.routes_without_action(app=app, open_routes=set()) == set()
