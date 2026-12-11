from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NO_CONTENT,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import collection_resolver, mcap_group_component_definition_resolver
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection


def test_v1_create_mcap_component_definition(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(
        session=db_session, collection_name="group", sample_type=SampleType.GROUP
    )
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.MCAP)],
    )
    front_id = components["front"].collection_id

    response = test_client.post(
        f"/api/v1/collections/{front_id}/mcap_component_definition",
        json={"mcap_data_type": "video_frame", "frame_id": "main", "channel_id": 3},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    definition = mcap_group_component_definition_resolver.get_by_collection_id(
        session=db_session, collection_id=front_id
    )
    assert definition is not None
    assert (definition.mcap_data_type, definition.frame_id, definition.channel_id) == (
        McapDataType.VIDEO_FRAME,
        "main",
        3,
    )


def test_v1_create_mcap_component_definition__not_component(
    test_client: TestClient, db_session: Session
) -> None:
    root = create_collection(session=db_session, collection_name="root")

    response = test_client.post(
        f"/api/v1/collections/{root.collection_id}/mcap_component_definition",
        json={"mcap_data_type": "point_cloud"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": f"Group component definition with collection_id '{root.collection_id}' "
        "does not exist."
    }


def test_v1_create_mcap_component_definition__not_mcap(
    test_client: TestClient, db_session: Session
) -> None:
    group = create_collection(
        session=db_session, collection_name="group", sample_type=SampleType.GROUP
    )
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("img", SampleType.IMAGE)],
    )
    img_id = components["img"].collection_id

    response = test_client.post(
        f"/api/v1/collections/{img_id}/mcap_component_definition",
        json={"mcap_data_type": "video_frame"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": f"Collection with id {img_id} is having sample type 'image', expected 'mcap'."
    }


def test_v1_create_mcap_component_definition__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/mcap_component_definition",
        json={"mcap_data_type": "point_cloud"},
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'collection.create' is not allowed."}
