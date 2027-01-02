from __future__ import annotations

from fastapi.testclient import TestClient

from lightly_studio.api import app as app_module
from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import HTTP_STATUS_OK
from tests.api.dependencies import helpers

_ACTIONS = [
    "annotation.write",
    "annotation_label.write",
    "caption.write",
    "classifier.read",
    "classifier.write",
    "collection.create",
    "collection.delete",
    "collection.update",
    "dataset.delete",
    "embedding.compute",
    "embedding.write",
    "evaluation.write",
    "export.create",
    "export.write",
    "metadata.write",
    "operator.run",
    "sample.create",
    "sample.update",
    "sampling.run",
    "settings.write",
    "tag.manage",
    "tag.write",
]


class _OtherAction(authorization.ActionBase):
    MEMBER_INVITE = "member.invite"
    MEMBER_REMOVE = "member.remove"


def test_get_capabilities(test_client: TestClient) -> None:
    response = test_client.get("/api/capabilities")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"actions": _ACTIONS}


def test_get_capabilities__override_denies(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.get("/api/capabilities")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"actions": []}


def test_get_capabilities__schema() -> None:
    schema = app_module.create_app().openapi()

    view = schema["components"]["schemas"]["CapabilitiesView"]
    assert view["properties"]["actions"]["items"] == {"$ref": "#/components/schemas/Action"}
    assert schema["components"]["schemas"]["Action"]["enum"] == _ACTIONS


def test_get_capabilities__extra_actions() -> None:
    other_app = app_module.create_app(actions=[_OtherAction])

    response = TestClient(other_app).get("/api/capabilities")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["actions"] == [
        *_ACTIONS,
        "member.invite",
        "member.remove",
    ]


def test_get_capabilities__extra_actions_denied() -> None:
    other_app = app_module.create_app(actions=[_OtherAction])
    other_app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = TestClient(other_app).get("/api/capabilities")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"actions": []}


def test_get_capabilities__extra_actions_in_schema() -> None:
    schema = app_module.create_app(actions=[_OtherAction]).openapi()

    values = [
        value
        for item in schema["components"]["schemas"]["CapabilitiesView"]["properties"]["actions"][
            "items"
        ]["anyOf"]
        for value in schema["components"]["schemas"][item["$ref"].split("/")[-1]]["enum"]
    ]
    assert values == [
        *_ACTIONS,
        "member.invite",
        "member.remove",
    ]
