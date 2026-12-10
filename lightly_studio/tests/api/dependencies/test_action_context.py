from __future__ import annotations

from uuid import UUID

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from lightly_studio.api.dependencies import action_context, identity
from lightly_studio.api.dependencies.identity import Identity, Role
from lightly_studio.change_log import action_context as change_log_action_context

_USER_ID = UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b")


@pytest.fixture
def app() -> FastAPI:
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
        }

    app = FastAPI()
    app.include_router(router)
    return app


def test_set_action_context__ui_request(app: FastAPI) -> None:
    response = TestClient(app).get("/api/context")

    assert response.json() == {
        "source": "ui",
        "actor_email": None,
        "actor_role": "admin",
        "actor_user_id": None,
    }


def test_set_action_context__v1_request(app: FastAPI) -> None:
    response = TestClient(app).get("/api/v1/context")

    assert response.json()["source"] == "api"


def test_set_action_context__sdk_header(app: FastAPI) -> None:
    response = TestClient(app).get("/api/v1/context", headers={"X-Action-Source": "sdk"})

    assert response.json()["source"] == "sdk"


def test_set_action_context__other_source_header_is_ignored(app: FastAPI) -> None:
    response = TestClient(app).get("/api/context", headers={"X-Action-Source": "operator"})

    assert response.json()["source"] == "ui"


def test_set_action_context__replaced_identity(app: FastAPI) -> None:
    app.dependency_overrides[identity.get_identity] = lambda: Identity(
        email="ana@example.com", role=Role.LABELER, user_id=_USER_ID
    )

    response = TestClient(app).get("/api/context")

    assert response.json()["actor_email"] == "ana@example.com"
    assert response.json()["actor_role"] == "labeler"
    assert response.json()["actor_user_id"] == str(_USER_ID)
