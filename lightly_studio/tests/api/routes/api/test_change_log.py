from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_OK
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_get_sample_change_log(db_session: Session, test_client: TestClient) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    image_id = image.sample_id
    car = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="car"
    )
    truck = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="truck"
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=car.annotation_label_id,
        annotation_data={"x": 50},
    )
    annotation_id = annotation.sample_id
    annotation_resolver.update_annotation_label(
        session=db_session,
        annotation_id=annotation_id,
        annotation_label_id=truck.annotation_label_id,
    )

    response = test_client.get(f"/api/samples/{image_id}/change-log")

    assert response.status_code == HTTP_STATUS_OK
    [entry] = response.json()
    assert entry["action_types"] == ["annotation.create", "annotation.update_label"]
    assert len(entry["action_ids"]) == 2
    assert entry["source"] == "system"
    assert entry["has_net_change"]
    [record] = entry["records"]
    assert record["op"] == "create"
    assert record["entity_id"] == str(annotation_id)
    assert record["before"] is None
    assert record["before_label_name"] is None
    assert record["after_label_name"] == "truck"
    assert record["after"]["x"] == 50


def test_get_sample_change_log__no_history(db_session: Session, test_client: TestClient) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)

    response = test_client.get(f"/api/samples/{image.sample_id}/change-log")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == []
