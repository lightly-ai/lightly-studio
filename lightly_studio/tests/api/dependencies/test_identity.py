from __future__ import annotations

from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from lightly_studio.api.dependencies import identity
from lightly_studio.api.dependencies.identity import Identity, IdentityDep, Role
from lightly_studio.api.routes.api import exceptions
from lightly_studio.api.routes.api.status import HTTP_STATUS_INTERNAL_SERVER_ERROR, HTTP_STATUS_OK

_USER_ID = "0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b"


@pytest.fixture
def app() -> FastAPI:
    app = FastAPI()
    exceptions.register_exception_handlers(app=app)

    @app.get("/identity")
    def _get_identity(user: IdentityDep) -> dict[str, str | None]:
        user_id = str(user.user_id) if user.user_id else None
        return {"email": user.email, "role": user.role.value, "user_id": user_id}

    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def test_get_identity(client: TestClient) -> None:
    response = client.get("/identity")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"email": None, "role": "admin", "user_id": None}


@pytest.mark.parametrize(
    "headers",
    [
        {"X-User-Email": "ada@example.com", "X-User-Role": "viewer"},
        {"X-User-Email": "ada@example.com"},
        {"X-User-Role": "viewer"},
        {"X-User-Email": ""},
        {"X-User-Id": _USER_ID},
    ],
)
def test_get_identity__with_headers(client: TestClient, headers: dict[str, str]) -> None:
    response = client.get("/identity", headers=headers)

    assert response.status_code == HTTP_STATUS_INTERNAL_SERVER_ERROR


def test_get_identity__override(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[identity.get_identity] = lambda: Identity(
        email="ada@example.com", role=Role.VIEWER, user_id=UUID(_USER_ID)
    )

    response = client.get("/identity", headers={"X-User-Email": "ignored@example.com"})

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"email": "ada@example.com", "role": "viewer", "user_id": _USER_ID}
