from __future__ import annotations

from uuid import UUID

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture

from lightly_studio.api.dependencies import action_context, identity
from lightly_studio.api.dependencies.identity import Identity, Role
from lightly_studio.change_log import action_context as change_log_action_context
from lightly_studio.plugins.operator_registry import operator_registry

_USER_ID = UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b")


@pytest.fixture
def app() -> FastAPI:
    router = APIRouter(prefix="/api", dependencies=[Depends(action_context.set_action_context)])

    # A sync endpoint runs in a worker thread, like most endpoints of the app.
    @router.get("/context", name="read_context")
    @router.get("/v1/context")
    def _get_context() -> dict[str, str | None]:
        return _context_json()

    @router.get("/async/context")
    async def _get_context_async() -> dict[str, str | None]:
        return _context_json()

    @router.post(
        "/operator/{operator_id}/context",
        dependencies=[Depends(action_context.set_operator_action_context)],
    )
    def _run_operator() -> dict[str, str | None]:
        return _context_json()

    app = FastAPI()
    app.include_router(router)
    return app


def test_set_action_context__ui_request(app: FastAPI) -> None:
    response = TestClient(app).get("/api/context")

    assert response.json()["source"] == "ui"
    assert response.json()["actor_user_id"] is None


def test_set_action_context__name_of_the_route(app: FastAPI) -> None:
    response = TestClient(app).get("/api/context")

    assert response.json()["name"] == "read_context"


def test_set_action_context__each_request_has_its_own_action_id(app: FastAPI) -> None:
    client = TestClient(app)

    first = client.get("/api/context").json()["action_id"]
    second = client.get("/api/context").json()["action_id"]

    assert first != second


def test_set_action_context__v1_request(app: FastAPI) -> None:
    response = TestClient(app).get("/api/v1/context")

    assert response.json()["source"] == "api"


def test_set_action_context__sdk_header(app: FastAPI) -> None:
    response = TestClient(app).get("/api/v1/context", headers={"X-Action-Source": "sdk"})

    assert response.json()["source"] == "sdk"


def test_set_action_context__sdk_header_any_case(app: FastAPI) -> None:
    response = TestClient(app).get("/api/v1/context", headers={"X-Action-Source": "SDK"})

    assert response.json()["source"] == "sdk"


def test_set_action_context__sdk_header_outside_public_api_is_ignored(app: FastAPI) -> None:
    response = TestClient(app).get("/api/context", headers={"X-Action-Source": "sdk"})

    assert response.json()["source"] == "ui"


def test_set_action_context__other_source_header_is_ignored(app: FastAPI) -> None:
    response = TestClient(app).get("/api/context", headers={"X-Action-Source": "operator"})

    assert response.json()["source"] == "ui"


def test_set_action_context__async_endpoint(app: FastAPI) -> None:
    response = TestClient(app).get("/api/async/context")

    assert response.json()["source"] == "ui"


def test_set_action_context__root_path(app: FastAPI) -> None:
    response = TestClient(app, root_path="/studio").get("/studio/api/v1/context")

    assert response.json()["source"] == "api"


def test_set_action_context__replaced_identity(app: FastAPI) -> None:
    app.dependency_overrides[identity.get_identity] = lambda: Identity(
        email="ana@example.com", role=Role.LABELER, user_id=_USER_ID
    )

    response = TestClient(app).get("/api/context")

    assert response.json()["actor_user_id"] == str(_USER_ID)


def test_set_operator_action_context(app: FastAPI) -> None:
    app.dependency_overrides[identity.get_identity] = lambda: Identity(
        email="ana@example.com", role=Role.LABELER, user_id=_USER_ID
    )

    response = TestClient(app).post("/api/operator/sam3/context")

    assert response.json()["source"] == "operator"
    assert response.json()["actor_user_id"] == str(_USER_ID)


def test_set_operator_action_context__operator_name(app: FastAPI, mocker: MockerFixture) -> None:
    operator = mocker.MagicMock()
    operator.name = "SAM3"
    get_by_id = mocker.patch.object(operator_registry, "get_by_id", return_value=operator)

    response = TestClient(app).post("/api/operator/sam3/context")

    assert response.json()["operator_name"] == "SAM3"
    get_by_id.assert_called_once_with(operator_id="sam3")


def test_set_operator_action_context__unknown_operator(app: FastAPI) -> None:
    response = TestClient(app).post("/api/operator/missing/context")

    assert response.json()["operator_name"] is None


def _context_json() -> dict[str, str | None]:
    context = change_log_action_context.current_action_context()
    assert context is not None
    return {
        "name": context.name,
        "action_id": str(context.action_id),
        "source": context.source.value,
        "actor_user_id": str(context.actor_user_id) if context.actor_user_id else None,
        "operator_name": context.operator_name,
    }
