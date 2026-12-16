from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import collection_resolver
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection


def test_v1_create_collection(test_client: TestClient, db_session: Session) -> None:
    response = test_client.post(
        "/api/v1/collections", json={"name": "root", "sample_type": "video"}
    )

    assert response.status_code == HTTP_STATUS_CREATED
    body = response.json()
    collection = collection_resolver.get_by_id(
        session=db_session, collection_id=UUID(body["collection_id"])
    )
    assert collection is not None
    assert (collection.name, collection.sample_type) == ("root", SampleType.VIDEO)
    assert (body["name"], body["parent_collection_id"]) == ("root", None)


def test_v1_create_collection__child(test_client: TestClient, db_session: Session) -> None:
    root = create_collection(session=db_session, collection_name="root")

    response = test_client.post(
        "/api/v1/collections",
        json={
            "name": "child",
            "sample_type": "image",
            "parent_collection_id": str(root.collection_id),
        },
    )

    assert response.status_code == HTTP_STATUS_CREATED
    body = response.json()
    assert body["parent_collection_id"] == str(root.collection_id)
    assert body["dataset_id"] == str(root.dataset_id)


def test_v1_create_collection__duplicate_name(test_client: TestClient, db_session: Session) -> None:
    create_collection(session=db_session, collection_name="root")

    response = test_client.post(
        "/api/v1/collections", json={"name": "root", "sample_type": "image"}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "A dataset named 'root' already exists." in response.json()["error"]


def test_v1_create_collection__unknown_parent(test_client: TestClient) -> None:
    parent_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.post(
        "/api/v1/collections",
        json={"name": "child", "sample_type": "image", "parent_collection_id": str(parent_id)},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Parent collection with id {parent_id} not found."}


def test_v1_create_collection__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        "/api/v1/collections", json={"name": "root", "sample_type": "image"}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'collection.create' is not allowed."}


def test_v1_get_or_create_child_collection(test_client: TestClient, db_session: Session) -> None:
    root = create_collection(
        session=db_session, collection_name="root", sample_type=SampleType.VIDEO
    )
    path = f"/api/v1/collections/{root.collection_id}/children:getOrCreate"

    created = test_client.post(path, json={"sample_type": "video_frame"})
    fetched = test_client.post(path, json={"sample_type": "video_frame"})

    assert created.status_code == HTTP_STATUS_OK
    assert created.json() == fetched.json()
    body = created.json()
    assert (body["name"], body["sample_type"]) == ("video_frame", "video_frame")
    assert body["parent_collection_id"] == str(root.collection_id)


def test_v1_get_or_create_child_collection__name_of_other_sample_type(
    test_client: TestClient, db_session: Session
) -> None:
    root = create_collection(session=db_session, collection_name="root")
    create_collection(
        session=db_session,
        collection_name="predictions",
        sample_type=SampleType.CAPTION,
        parent_collection_id=root.collection_id,
    )

    response = test_client.post(
        f"/api/v1/collections/{root.collection_id}/children:getOrCreate",
        json={"sample_type": "annotation", "name": "predictions"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "belongs to caption samples" in response.json()["error"]


def test_v1_get_or_create_child_collection__unknown_parent(test_client: TestClient) -> None:
    parent_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.post(
        f"/api/v1/collections/{parent_id}/children:getOrCreate",
        json={"sample_type": "video_frame"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Collection with id {parent_id} not found."}


def test_v1_create_group_components(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(
        session=db_session, collection_name="group", sample_type=SampleType.GROUP
    )

    response = test_client.post(
        f"/api/v1/collections/{group.collection_id}/components",
        json={"components": [["vid", "video"], ["img", "image"]]},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    body = response.json()
    assert list(body) == ["vid", "img"]
    assert (body["vid"]["sample_type"], body["img"]["sample_type"]) == ("video", "image")
    assert body["img"]["parent_collection_id"] == str(group.collection_id)
    assert body["img"]["group_component_definition"] == {
        "group_component_name": "img",
        "group_component_index": 1,
    }


def test_v1_create_group_components__not_group(
    test_client: TestClient, db_session: Session
) -> None:
    root = create_collection(session=db_session, collection_name="root")

    response = test_client.post(
        f"/api/v1/collections/{root.collection_id}/components",
        json={"components": [["img", "image"]]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": "Can only create group components for collections of type GROUP."
    }


def test_v1_create_group_components__unknown_parent(test_client: TestClient) -> None:
    parent_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.post(
        f"/api/v1/collections/{parent_id}/components", json={"components": [["img", "image"]]}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Parent collection with id '{parent_id}' does not exist."}


def test_v1_create_group_components__duplicate_name(
    test_client: TestClient, db_session: Session
) -> None:
    group = create_collection(
        session=db_session, collection_name="group", sample_type=SampleType.GROUP
    )

    response = test_client.post(
        f"/api/v1/collections/{group.collection_id}/components",
        json={"components": [["img", "image"], ["img", "video"]]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Duplicate component name 'img' in group components."}


def test_v1_create_group_components__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/components", json={"components": [["img", "image"]]}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'collection.create' is not allowed."}


def test_v1_read_collections(test_client: TestClient, db_session: Session) -> None:
    newer = create_collection(session=db_session, collection_name="newer")
    older = create_collection(session=db_session, collection_name="older")
    newer.created_at = datetime(2026, 1, 2, tzinfo=timezone.utc)
    older.created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.commit()
    create_collection(
        session=db_session, collection_name="child", parent_collection_id=older.collection_id
    )

    response = test_client.get("/api/v1/collections")

    assert [c["name"] for c in response.json()] == ["older", "newer"]


def test_v1_read_collections__by_name(test_client: TestClient, db_session: Session) -> None:
    root = create_collection(session=db_session, collection_name="root")
    create_collection(session=db_session, collection_name="other")

    response = test_client.get("/api/v1/collections", params={"name": "root"})

    assert [c["collection_id"] for c in response.json()] == [str(root.collection_id)]


def test_v1_read_collections__by_parent(test_client: TestClient, db_session: Session) -> None:
    root = create_collection(session=db_session, collection_name="root")
    create_collection(
        session=db_session, collection_name="child", parent_collection_id=root.collection_id
    )

    response = test_client.get(
        "/api/v1/collections", params={"parent_collection_id": str(root.collection_id)}
    )

    assert [c["name"] for c in response.json()] == ["child"]


def test_v1_read_collection(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, collection_name="root")

    response = test_client.get(f"/api/v1/collections/{collection.collection_id}")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["name"] == "root"


def test_v1_read_collection__not_found(test_client: TestClient) -> None:
    collection_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.get(f"/api/v1/collections/{collection_id}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_read_group_components(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.IMAGE), ("back", SampleType.VIDEO)],
    )

    response = test_client.get(f"/api/v1/collections/{group.collection_id}/components")

    assert response.status_code == HTTP_STATUS_OK
    assert {
        name: (c["collection_id"], c["sample_type"], c["group_component_definition"])
        for name, c in response.json().items()
    } == {
        "front": (
            str(components["front"].collection_id),
            "image",
            {"group_component_name": "front", "group_component_index": 0},
        ),
        "back": (
            str(components["back"].collection_id),
            "video",
            {"group_component_name": "back", "group_component_index": 1},
        ),
    }


def test_v1_read_group_components__not_found(test_client: TestClient) -> None:
    collection_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.get(f"/api/v1/collections/{collection_id}/components")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_read_group_components__not_group(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)

    response = test_client.get(f"/api/v1/collections/{collection.collection_id}/components")

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
