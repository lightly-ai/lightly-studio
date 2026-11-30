from __future__ import annotations

import re
from uuid import uuid4

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import HTTP_STATUS_FORBIDDEN
from tests.api.dependencies import helpers


def _routes_with_action() -> list[tuple[str, str]]:
    """Returns the `(method, path)` pairs of the routes that name an action."""
    without_action = authorization.routes_without_action(app=app, open_routes=set())
    return sorted(
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
        if f"{method} {route.path}" not in without_action
    )


@pytest.mark.parametrize(("method", "path"), _routes_with_action())
def test_route_with_action__forbidden(test_client: TestClient, method: str, path: str) -> None:
    # The check of the action runs before the route reads its parameters or the database.
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy
    url = re.sub(r"\{[^}]+\}", str(uuid4()), path)

    response = test_client.request(method=method, url=url, json={})

    assert response.status_code == HTTP_STATUS_FORBIDDEN
