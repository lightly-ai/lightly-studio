"""Tests for the FastAPI app factory."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import ColumnElement, exists
from sqlmodel import Session, col

from lightly_studio.api import app as app_module
from lightly_studio.api.dependencies import action_context, export, identity
from lightly_studio.api.dependencies.identity import Identity, IdentityDep, Role
from lightly_studio.api.replaceable import Replaceable
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_OK,
)
from lightly_studio.database import db_manager
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NamedFilterError, UnauthenticatedError
from lightly_studio.models.caption import CaptionTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import image_resolver, tag_resolver
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.named_filters import NamedFilter
from tests.api.dependencies import helpers
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_caption,
    create_collection,
    create_image,
    create_tag,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_helpers

_ADA = Identity(email="ada@example.com", role=Role.VIEWER, user_id=None)
_EVEN_IMAGES = {"filter_type": "image", "sample_filter": {"named_filters": {"parity": ["even"]}}}


def test_create_app__serves_extra_router_before_webapp_catch_all() -> None:
    app = app_module.create_app(routers=[_extra_router()])

    response = TestClient(app).get("/api/extra/ping")
    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"status": "ok"}
    assert _route_paths(app=app).index("/api/extra/ping") < _route_paths(app=app).index(
        "/{path:path}"
    )


def test_create_app__allowed_origins() -> None:
    client = TestClient(app_module.create_app(allowed_origins=["https://studio.example.com"]))

    allowed = client.get("/healthz", headers={"Origin": "https://studio.example.com"})
    vite = client.get("/healthz", headers={"Origin": "http://localhost:5173"})

    assert allowed.headers["access-control-allow-origin"] == "https://studio.example.com"
    assert "access-control-allow-origin" not in vite.headers


def test_create_app__no_allowed_origins() -> None:
    client = TestClient(app_module.create_app(allowed_origins=()))

    response = client.get("/healthz", headers={"Origin": "http://localhost:5173"})

    assert "access-control-allow-origin" not in response.headers


def test_create_app__api_routes_set_the_action_context() -> None:
    app = app_module.create_app()

    api_routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/api/")
    ]
    routes_without_context = [
        route.path
        for route in api_routes
        if action_context.set_action_context
        not in [dependency.call for dependency in route.dependant.dependencies]
    ]
    assert api_routes
    assert routes_without_context == []


def test_create_app__extra_router_needs_no_identity() -> None:
    def _reject_request() -> Identity:
        raise UnauthenticatedError("The request has no user.")

    app = app_module.create_app(
        routers=[_extra_router()], replace=Replaceable(get_identity=_reject_request)
    )

    # For example a route that another service calls with a shared secret.
    response = TestClient(app).get("/api/extra/ping")
    assert response.status_code == HTTP_STATUS_OK


def test_create_app__extra_router_keeps_operation_ids() -> None:
    app = app_module.create_app(routers=[_extra_router()])

    paths = app.openapi()["paths"]
    assert paths["/api/extra/ping"]["get"]["operationId"] == "extra_ping"
    assert paths["/api/version"]["get"]["operationId"] == "get_version"


def test_create_app__repeated_calls_do_not_duplicate_routes() -> None:
    first = app_module.create_app(routers=[_extra_router()])
    second = app_module.create_app(routers=[_extra_router()])
    plain = app_module.create_app()

    assert _route_paths(app=first) == _route_paths(app=second)
    assert _route_paths(app=first).count("/api/extra/ping") == 1
    assert _route_paths(app=plain) == _route_paths(app=app_module.app)


def test_create_app__replace() -> None:
    app = app_module.create_app(
        routers=[_identity_router()], replace=Replaceable(get_identity=_get_ada)
    )

    response = TestClient(app).get("/api/whoami")
    assert response.json() == {"email": "ada@example.com", "role": "viewer"}
    assert app.dependency_overrides == {identity.get_identity: _get_ada}


def test_create_app__replace_scene_update_frame_marker() -> None:
    app = app_module.create_app(
        replace=Replaceable(get_scene_update_frame_marker=helpers.get_fake_frame_marker)
    )

    assert app.dependency_overrides == {
        export.get_scene_update_frame_marker: helpers.get_fake_frame_marker
    }


def test_create_app__replace_with_default() -> None:
    app = app_module.create_app(replace=Replaceable(get_identity=identity.get_identity))

    assert app.dependency_overrides == {}


def test_create_app__replace_per_app() -> None:
    replaced = app_module.create_app(
        routers=[_identity_router()], replace=Replaceable(get_identity=_get_ada)
    )
    plain = app_module.create_app(routers=[_identity_router()])

    assert TestClient(replaced).get("/api/whoami").json() == {
        "email": "ada@example.com",
        "role": "viewer",
    }
    assert TestClient(plain).get("/api/whoami").json() == {"email": None, "role": "admin"}
    assert plain.dependency_overrides == {}


def test_create_app__named_filters__image_list_with_tag_filter(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    ids = _create_images(
        session=db_session, collection_id=collection_id, texts=["even", "odd", "even"]
    )
    tag_id = create_tag(session=db_session, collection_id=collection_id).tag_id
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag_id, sample_ids=[ids[0], ids[1]]
    )
    client = _create_client(session=db_session, named_filters={"parity": _parity})

    sample_filter = {"tag_ids": [str(tag_id)], "named_filters": {"parity": ["even"]}}
    response = client.post(
        f"/api/collections/{collection_id}/images/list",
        json={"filters": {"sample_filter": sample_filter}},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert [image["sample_id"] for image in response.json()["data"]] == [str(ids[0])]
    assert response.json()["total_count"] == 1


def test_create_app__named_filters__annotation_class_counts(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    ids = _create_images(session=db_session, collection_id=collection_id, texts=["even", "odd"])
    label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    )
    for sample_id in ids:
        create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=sample_id,
            annotation_label_id=label.annotation_label_id,
        )
    client = _create_client(session=db_session, named_filters={"parity": _parity})

    response = client.post(
        f"/api/collections/{collection_id}/images/annotations/count", json={"filter": _EVEN_IMAGES}
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [{"label_name": "cat", "current_count": 1, "total_count": 2}]


def test_create_app__named_filters__image_export_count(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    _create_images(session=db_session, collection_id=collection_id, texts=["even", "odd", "even"])
    client = _create_client(session=db_session, named_filters={"parity": _parity})

    response = client.post(
        f"/api/collections/{collection_id}/export/stats", json={"collection_filter": _EVEN_IMAGES}
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == 2


def test_create_app__named_filters__tag_by_filter(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    ids = _create_images(session=db_session, collection_id=collection_id, texts=["even", "odd"])
    tag_id = create_tag(session=db_session, collection_id=collection_id).tag_id
    client = _create_client(session=db_session, named_filters={"parity": _parity})

    response = client.post(
        f"/api/collections/{collection_id}/tags/{tag_id}/add/samples_by_filter",
        json={"filter": _EVEN_IMAGES},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    tagged_ids = image_resolver.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter.model_validate({"sample_filter": {"tag_ids": [tag_id]}}),
    )
    assert list(tagged_ids) == [ids[0]]


def test_create_app__named_filters__mcap_sequence_list(db_session: Session) -> None:
    first = mcap_helpers.create_mcap_sequence(session=db_session)
    second = mcap_helpers.add_mcap_sequence(session=db_session, fixture=first)
    collection_id = first.sequence_collection.collection_id
    for sequence, text in ((first, "even"), (second, "odd")):
        create_caption(
            session=db_session,
            collection_id=collection_id,
            parent_sample_id=sequence.sample_id,
            text=text,
        )
    client = _create_client(session=db_session, named_filters={"parity": _parity})

    response = client.post(
        f"/api/collections/{collection_id}/mcap-sequences/list",
        json={"filter": {"sample_filter": {"named_filters": {"parity": ["odd"]}}}},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert [item["sample_id"] for item in response.json()["data"]] == [str(second.sample_id)]
    assert response.json()["total_count"] == 1


@pytest.mark.parametrize(
    ("chosen_filters", "error"),
    [
        ({"color": ["even"]}, "There is no filter with the name 'color'."),
        ({"parity": ["blue"]}, "Unknown parity 'blue'."),
    ],
)
def test_create_app__named_filters__bad_request(
    db_session: Session, chosen_filters: dict[str, list[str]], error: str
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    client = _create_client(session=db_session, named_filters={"parity": _parity})

    response = client.post(
        f"/api/collections/{collection_id}/images/list",
        json={"filters": {"sample_filter": {"named_filters": chosen_filters}}},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": error}


def test_app__knows_no_named_filter(db_session: Session, test_client: TestClient) -> None:
    collection_id = create_collection(session=db_session).collection_id

    response = test_client.post(
        f"/api/collections/{collection_id}/images/list", json={"filters": _EVEN_IMAGES}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "There is no filter with the name 'parity'."}


def test_create_app__named_filters__per_app(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    ids = _create_images(session=db_session, collection_id=collection_id, texts=["even", "odd"])
    client = _create_client(session=db_session, named_filters={"parity": _parity})
    inverted_client = _create_client(
        session=db_session, named_filters={"parity": lambda values: ~_parity(values=values)}
    )

    url = f"/api/collections/{collection_id}/images/sample_ids"
    body = {"filters": _EVEN_IMAGES}
    assert client.post(url, json=body).json() == [str(ids[0])]
    assert inverted_client.post(url, json=body).json() == [str(ids[1])]
    assert client.post(url, json=body).json() == [str(ids[0])]


def test_create_app__named_filters__extra_router(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    ids = _create_images(session=db_session, collection_id=collection_id, texts=["even", "odd"])
    router = APIRouter()

    # The built-in routes of the other tests are sync, so this one is async.
    @router.post("/extra/{collection_id}")
    async def list_ids(session: SessionDep, collection_id: UUID, body: ImageFilter) -> list[UUID]:
        return list(
            image_resolver.get_sample_ids(
                session=session, collection_id=collection_id, filters=body
            )
        )

    client = _create_client(session=db_session, named_filters={"parity": _parity}, routers=[router])
    response = client.post(f"/api/extra/{collection_id}", json=_EVEN_IMAGES)

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [str(ids[0])]


def _extra_router() -> APIRouter:
    router = APIRouter(prefix="/extra", tags=["extra"])

    @router.get("/ping", operation_id="extra_ping")
    def ping() -> dict[str, str]:
        return {"status": "ok"}

    return router


def _route_paths(app: FastAPI) -> list[str]:
    return [route.path for route in app.routes if isinstance(route, APIRoute)]


def _identity_router() -> APIRouter:
    router = APIRouter()

    @router.get("/whoami")
    def whoami(user: IdentityDep) -> dict[str, str | None]:
        return {"email": user.email, "role": user.role.value}

    return router


def _get_ada() -> Identity:
    return _ADA


def _parity(values: Sequence[str]) -> ColumnElement[bool]:
    """Matches the samples that have a chosen value as a caption."""
    for value in values:
        if value not in ("even", "odd"):
            raise NamedFilterError(f"Unknown parity '{value}'.")
    return exists().where(
        col(CaptionTable.parent_sample_id) == col(SampleTable.sample_id),
        col(CaptionTable.text).in_(values),
    )


def _create_client(
    session: Session,
    named_filters: Mapping[str, NamedFilter],
    routers: Sequence[APIRouter] = (),
) -> TestClient:
    app = app_module.create_app(routers=routers, named_filters=named_filters)
    app.dependency_overrides[db_manager._session_dependency] = lambda: session
    return TestClient(app)


def _create_images(session: Session, collection_id: UUID, texts: Sequence[str]) -> list[UUID]:
    """Creates one image for each caption text."""
    sample_ids = []
    for index, text in enumerate(texts):
        image = create_image(
            session=session, collection_id=collection_id, file_path_abs=f"{index}.png"
        )
        create_caption(
            session=session,
            collection_id=collection_id,
            parent_sample_id=image.sample_id,
            text=text,
        )
        sample_ids.append(image.sample_id)
    return sample_ids
