from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.models.attribute import AttributeOptionTable, AttributeTable
from lightly_studio.resolvers import attribute_resolver
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection

MISSING_ID = UUID("00000000-0000-0000-0000-000000000001")


def test_v1_read_attributes(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    parked = AttributeTable(dataset_id=dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    no = AttributeOptionTable(attribute_id=parked.attribute_id, name="no", position=1)
    db_session.add_all([yes, no])
    db_session.commit()

    response = test_client.get(f"/api/v1/datasets/{dataset_id}/attributes")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "attributes": [
            {
                "attribute_id": str(parked.attribute_id),
                "name": "parked",
                "options": [
                    {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
                    {"attribute_option_id": str(no.attribute_option_id), "name": "no"},
                ],
            }
        ]
    }


def test_v1_read_attributes__dataset_not_found(test_client: TestClient) -> None:
    response = test_client.get(f"/api/v1/datasets/{MISSING_ID}/attributes")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Dataset with ID {MISSING_ID} not found."}


def test_v1_add_attributes(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    test_client.post(
        f"/api/v1/datasets/{dataset_id}/attributes:add",
        json={"definitions": [{"name": "parked", "option_names": ["yes"]}]},
    )

    response = test_client.post(
        f"/api/v1/datasets/{dataset_id}/attributes:add",
        json={
            "definitions": [
                {"name": "parked", "option_names": ["yes", "no"]},
                {"name": "visibility", "option_names": ["poor", "good"]},
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "created": [{"name": "visibility", "option_names": ["poor", "good"]}],
        "updated_count": 1,
    }
    assert {
        attribute.name: [option.name for option in attribute.options]
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=dataset_id
        )
    } == {"parked": ["yes", "no"], "visibility": ["poor", "good"]}


def test_v1_add_attributes__not_valid(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id

    response = test_client.post(
        f"/api/v1/datasets/{dataset_id}/attributes:add",
        json={
            "definitions": [
                {"name": "parked", "option_names": ["yes", "no"]},
                {"name": " ", "option_names": ["poor"]},
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "An attribute name must not be empty."}
    assert attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id) == []


def test_v1_add_attributes__too_many(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    definition = {"name": "parked", "option_names": ["yes", "no"]}

    response = test_client.post(
        f"/api/v1/datasets/{dataset_id}/attributes:add",
        json={"definitions": [definition] * 1001},
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_add_attributes__forbidden(test_client: TestClient, db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/datasets/{dataset_id}/attributes:add",
        json={"definitions": [{"name": "parked", "option_names": ["yes", "no"]}]},
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'annotation_label.write' is not allowed."}
    assert attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id) == []


def test_v1_add_attributes__dataset_not_found(test_client: TestClient) -> None:
    response = test_client.post(
        f"/api/v1/datasets/{MISSING_ID}/attributes:add",
        json={"definitions": [{"name": "parked", "option_names": ["yes", "no"]}]},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
