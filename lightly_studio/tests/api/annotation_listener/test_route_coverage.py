"""Tests that every route that writes annotations tells the annotation listener."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api import app as app_module
from lightly_studio.api.dependencies import annotation_listener, authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
)
from lightly_studio.resolvers import annotation_resolver
from tests.api.annotation_listener import helpers
from tests.api.annotation_listener.helpers import FakeListener
from tests.helpers_resolvers import (
    create_collection,
    create_image,
)

# The routes that check `Action.ANNOTATION_WRITE` but never write annotations, so they never
# have a sample to tell the listener about.
_ROUTES_WITHOUT_ANNOTATION_WRITES = {
    # Assisted labeling returns previews and saves nothing.
    "POST /api/annotate/interactive",
    "POST /api/annotate/instances",
    "POST /api/annotate/models/predict",
    # Creates object tracks, which have no annotations yet.
    "POST /api/v1/object_tracks:create",
    # Deletes only object tracks that have no annotations.
    "POST /api/v1/object_tracks:deleteEmpty",
}


def test_every_annotation_write_route_depends_on_the_listener() -> None:
    app = app_module.create_app()
    write_routes = {
        f"{method} {route.path}": route
        for route in app.routes
        if isinstance(route, APIRoute) and _checks_annotation_write(dependant=route.dependant)
        for method in route.methods
    }

    without_listener = {
        name
        for name, route in write_routes.items()
        if annotation_listener.get_annotation_listener not in _calls(dependant=route.dependant)
    }

    assert without_listener == _ROUTES_WITHOUT_ANNOTATION_WRITES
    # Guards the walk itself: the app has many annotation write routes.
    assert len(write_routes) > len(_ROUTES_WITHOUT_ANNOTATION_WRITES)


def test_listener__not_called_on_failed_write(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    _, _, annotation_id = helpers.create_box(session=db_session)

    # The unknown ID fails the delete, which then deletes nothing.
    response = client.post(
        "/api/v1/annotations:delete", json={"annotation_ids": [str(annotation_id), str(uuid4())]}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert listener.calls == []
    assert annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)


def test_listener__tag_write_not_called(
    client: TestClient, db_session: Session, listener: FakeListener
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)

    response = client.post(
        f"/api/v1/collections/{collection_id}/tags:add",
        json={"tag_name": "cat", "sample_ids": [str(image.sample_id)]},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    assert listener.calls == []


def _checks_annotation_write(dependant: Dependant) -> bool:
    """Returns True if `dependant` checks `Action.ANNOTATION_WRITE`, also indirectly."""
    for sub_dependant in dependant.dependencies:
        call = sub_dependant.call
        if (
            call is not None
            and getattr(call, "__module__", None) == authorization.__name__
            and call.__qualname__.startswith(f"{authorization.require.__name__}.<locals>.")
            and getattr(call, "action", None) == Action.ANNOTATION_WRITE
        ):
            return True
        if _checks_annotation_write(dependant=sub_dependant):
            return True
    return False


def _calls(dependant: Dependant) -> set[Callable[..., Any]]:
    """Returns the dependency functions of `dependant`, also indirect ones."""
    calls: set[Callable[..., Any]] = set()
    for sub_dependant in dependant.dependencies:
        if sub_dependant.call is not None:
            calls.add(sub_dependant.call)
        calls |= _calls(dependant=sub_dependant)
    return calls
