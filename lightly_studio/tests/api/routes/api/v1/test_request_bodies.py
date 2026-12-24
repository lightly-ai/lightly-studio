from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from lightly_studio.api.app import create_app
from lightly_studio.api.routes.api.status import HTTP_STATUS_UNPROCESSABLE_ENTITY

SCHEMA_REF_PREFIX = "#/components/schemas/"


def test_v1_request_bodies__forbid_unknown_fields() -> None:
    is_strict_by_model = _get_v1_models(operation_key="requestBody")

    # A body model, a nested model and a model in a union.
    assert {"CaptionAddRequest", "CaptionCreate", "StringExpr"} <= is_strict_by_model.keys()
    lenient_models = [name for name, is_strict in is_strict_by_model.items() if not is_strict]
    assert lenient_models == [], 'Set `extra="forbid"` in the `model_config` of each model.'


def test_v1_responses__ignore_unknown_fields() -> None:
    is_strict_by_model = _get_v1_models(operation_key="responses")

    # A nested model that is almost the same in a request.
    assert "MetadataRecord" in is_strict_by_model
    strict_models = [name for name, is_strict in is_strict_by_model.items() if is_strict]
    assert strict_models == [], "A client must ignore the new response fields of a newer server."


@pytest.mark.parametrize(
    ("body", "location"),
    [
        ({"captions": [], "unknown": 1}, ["body", "unknown"]),
        (
            {"captions": [{"parent_sample_id": str(UUID(int=1)), "text": "a cat", "unknown": 1}]},
            ["body", "captions", 0, "unknown"],
        ),
    ],
)
def test_v1_request_bodies__unknown_field(
    test_client: TestClient, body: dict[str, Any], location: list[str | int]
) -> None:
    response = test_client.post(f"/api/v1/collections/{UUID(int=2)}/captions:add", json=body)

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY
    (error,) = response.json()["detail"]
    assert (error["type"], error["loc"]) == ("extra_forbidden", location)


def _get_v1_models(operation_key: str) -> dict[str, bool]:
    """Return if each model in the requests or the responses of `/api/v1` forbids extra fields."""
    openapi = create_app().openapi()
    schemas = openapi["components"]["schemas"]
    operation_parts = [
        operation[operation_key]
        for path, path_item in openapi["paths"].items()
        if path.startswith("/api/v1/")
        for operation in path_item.values()
        if operation_key in operation
    ]
    names = _get_referenced_schema_names(node=operation_parts, schemas=schemas)
    # Only a model has `properties`. An enum or a dict does not.
    return {
        name: schemas[name].get("additionalProperties") is False
        for name in sorted(names)
        if "properties" in schemas[name]
    }


def _get_referenced_schema_names(node: object, schemas: dict[str, Any]) -> set[str]:
    """Return the names of the schemas that `node` refers to, also through other schemas."""
    names: set[str] = set()
    pending = list(_iter_refs(node=node))
    while pending:
        name = pending.pop().removeprefix(SCHEMA_REF_PREFIX)
        if name not in names:
            names.add(name)
            pending.extend(_iter_refs(node=schemas[name]))
    return names


def _iter_refs(node: object) -> Iterator[str]:
    if isinstance(node, dict):
        if isinstance(node.get("$ref"), str):
            yield node["$ref"]
        for value in node.values():
            yield from _iter_refs(node=value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_refs(node=item)
