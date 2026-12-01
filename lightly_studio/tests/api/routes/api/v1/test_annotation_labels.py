from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from tests.helpers_resolvers import create_annotation_label, create_collection


def test_v1_get_or_create_annotation_labels(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session)
    cat = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="cat"
    )
    url = f"/api/v1/datasets/{collection.dataset_id}/annotation_labels:getOrCreate"

    response = test_client.post(url, json={"label_names": ["dog", "cat", "dog"]})

    assert response.status_code == HTTP_STATUS_OK
    labels = response.json()["labels"]
    assert [label["annotation_label_name"] for label in labels] == ["dog", "cat"]
    assert labels[1]["annotation_label_id"] == str(cat.annotation_label_id)


def test_v1_get_or_create_annotation_labels__dataset_not_found(test_client: TestClient) -> None:
    dataset_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.post(
        f"/api/v1/datasets/{dataset_id}/annotation_labels:getOrCreate",
        json={"label_names": ["cat"]},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_get_or_create_annotation_labels__too_many_names(test_client: TestClient) -> None:
    dataset_id = UUID("00000000-0000-0000-0000-000000000001")
    label_names = [f"class_{i}" for i in range(1001)]

    response = test_client.post(
        f"/api/v1/datasets/{dataset_id}/annotation_labels:getOrCreate",
        json={"label_names": label_names},
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY
