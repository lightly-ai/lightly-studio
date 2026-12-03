from __future__ import annotations

from uuid import UUID

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from lightly_studio.api.dependencies import action_context, identity
from lightly_studio.change_log import action_context as change_log_action_context

_GROUP_ID = "5a0c8a7e-3f1b-4b8e-9d0a-2f6c1e7b9a44"
_USER_ID = "0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b"


@pytest.fixture
def client() -> TestClient:
    router = APIRouter(prefix="/api", dependencies=[Depends(action_context.set_action_context)])

    # A sync endpoint runs in a worker thread, like most endpoints of the app.
    @router.get("/context")
    @router.get("/v1/context")
    def _get_context() -> dict[str, str | None]:
        context = change_log_action_context.current_action_context()
        return {
            "source": context.source.value,
            "actor_email": context.actor_email,
            "actor_role": context.actor_role,
            "actor_user_id": str(context.actor_user_id) if context.actor_user_id else None,
            "group_id": str(context.group_id) if context.group_id else None,
        }

    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_set_action_context__ui_request(client: TestClient) -> None:
    response = client.get("/api/context")

    assert response.json() == {
        "source": "ui",
        "actor_email": None,
        "actor_role": "admin",
        "actor_user_id": None,
        "group_id": None,
    }


def test_set_action_context__v1_request(client: TestClient) -> None:
    response = client.get("/api/v1/context")

    assert response.json()["source"] == "api"


def test_set_action_context__sdk_header(client: TestClient) -> None:
    response = client.get("/api/v1/context", headers={"X-Action-Source": "sdk"})

    assert response.json()["source"] == "sdk"


def test_set_action_context__unknown_source_header_is_ignored(client: TestClient) -> None:
    response = client.get("/api/context", headers={"X-Action-Source": "operator"})

    assert response.json()["source"] == "ui"


def test_set_action_context__group_header(client: TestClient) -> None:
    response = client.get("/api/context", headers={"X-Action-Group": _GROUP_ID})

    assert response.json()["group_id"] == _GROUP_ID


def test_set_action_context__invalid_group_header(client: TestClient) -> None:
    response = client.get("/api/context", headers={"X-Action-Group": "not-a-uuid"})

    assert response.json()["group_id"] is None


def test_set_action_context__proxy_identity(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[identity.get_identity] = identity.get_proxy_identity

    response = client.get(
        "/api/context",
        headers={
            "X-User-Email": "ana@example.com",
            "X-User-Role": "labeler",
            "X-User-Id": _USER_ID,
        },
    )

    assert response.json()["actor_email"] == "ana@example.com"
    assert response.json()["actor_role"] == "labeler"
    assert UUID(response.json()["actor_user_id"]) == UUID(_USER_ID)
