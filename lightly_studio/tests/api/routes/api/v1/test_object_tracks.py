from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.models.annotation.object_track import (
    MAX_FREE_OBJECT_TRACK_NUMBERS,
    MAX_OBJECT_TRACKS_PER_REQUEST,
    ObjectTrackCreate,
)
from lightly_studio.resolvers import object_track_resolver
from tests.helpers_resolvers import create_collection

MISSING_ID = UUID("00000000-0000-0000-0000-000000000001")


def test_v1_create_object_tracks(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    tracks = [
        {"object_track_number": 2, "dataset_id": str(dataset_id), "source_track_id": 7},
        {"object_track_number": 5, "dataset_id": str(dataset_id)},
    ]

    response = test_client.post("/api/v1/object_tracks:create", json={"tracks": tracks})

    assert response.status_code == HTTP_STATUS_CREATED
    track_ids = [UUID(track_id) for track_id in response.json()["object_track_ids"]]
    created = object_track_resolver.get_by_ids(session=db_session, object_track_ids=track_ids)
    track_by_id = {track.object_track_id: track for track in created}
    assert [
        (
            track_by_id[track_id].object_track_number,
            track_by_id[track_id].source_track_id,
            track_by_id[track_id].dataset_id,
        )
        for track_id in track_ids
    ] == [(2, 7, dataset_id), (5, None, dataset_id)]


@pytest.mark.parametrize("is_missing_parent", [True, False], ids=["missing", "other dataset"])
def test_v1_create_object_tracks__parent_not_in_dataset(
    test_client: TestClient, db_session: Session, is_missing_parent: bool
) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    other_dataset_id = create_collection(session=db_session).dataset_id
    (other_track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=other_dataset_id)],
    )
    parent_id = MISSING_ID if is_missing_parent else other_track_id
    track = {
        "object_track_number": 1,
        "dataset_id": str(dataset_id),
        "parent_object_track_id": str(parent_id),
    }

    response = test_client.post("/api/v1/object_tracks:create", json={"tracks": [track]})

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert str(parent_id) in response.json()["error"]
    assert (
        object_track_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id) == []
    )


def test_v1_create_object_tracks__dataset_not_found(test_client: TestClient) -> None:
    track = {"object_track_number": 1, "dataset_id": str(MISSING_ID)}

    response = test_client.post("/api/v1/object_tracks:create", json={"tracks": [track]})

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_create_object_tracks__too_many_tracks(test_client: TestClient) -> None:
    track = {"object_track_number": 1, "dataset_id": str(MISSING_ID)}

    response = test_client.post(
        "/api/v1/object_tracks:create",
        json={"tracks": [track] * (MAX_OBJECT_TRACKS_PER_REQUEST + 1)},
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_get_free_object_track_numbers(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=2, dataset_id=dataset_id)],
    )

    response = test_client.get(
        f"/api/v1/datasets/{dataset_id}/free_object_track_numbers", params={"count": 3}
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["object_track_numbers"] == [1, 3, 4]


def test_v1_get_free_object_track_numbers__dataset_not_found(test_client: TestClient) -> None:
    response = test_client.get(
        f"/api/v1/datasets/{MISSING_ID}/free_object_track_numbers", params={"count": 1}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_get_free_object_track_numbers__count_too_large(test_client: TestClient) -> None:
    response = test_client.get(
        f"/api/v1/datasets/{MISSING_ID}/free_object_track_numbers",
        params={"count": MAX_FREE_OBJECT_TRACK_NUMBERS + 1},
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_delete_empty_object_tracks(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    (parent_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=dataset_id)],
    )
    (child_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=2, dataset_id=dataset_id, parent_object_track_id=parent_id
            )
        ],
    )
    body = {"object_track_ids": [str(child_id), str(MISSING_ID)]}

    response = test_client.post("/api/v1/object_tracks:deleteEmpty", json=body)

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"deleted_count": 2}
    assert (
        object_track_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id) == []
    )


def test_v1_delete_empty_object_tracks__too_many_ids(test_client: TestClient) -> None:
    body = {"object_track_ids": [str(MISSING_ID)] * (MAX_OBJECT_TRACKS_PER_REQUEST + 1)}

    response = test_client.post("/api/v1/object_tracks:deleteEmpty", json=body)

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY
