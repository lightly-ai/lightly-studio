from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import collection_resolver, mcap_group_component_definition_resolver
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection


def test_v1_create_mcap_components(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(
        session=db_session, collection_name="group", sample_type=SampleType.GROUP
    )

    response = test_client.post(
        f"/api/v1/collections/{group.collection_id}/mcap_components",
        json={"components": [["front", "video_frame"], ["lidar", "point_cloud"]]},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    components = collection_resolver.get_group_components(
        session=db_session, parent_collection_id=group.collection_id
    )
    assert {name: c.sample_type for name, c in components.items()} == {
        "front": SampleType.MCAP,
        "lidar": SampleType.MCAP,
    }
    created = mcap_group_component_definition_resolver.get_components_by_group_collection_id(
        session=db_session, group_collection_id=group.collection_id
    )
    assert [(c.name, c.mcap_data_type) for c in created] == [
        ("front", McapDataType.VIDEO_FRAME),
        ("lidar", McapDataType.POINT_CLOUD),
    ]


def test_v1_create_mcap_components__not_group(test_client: TestClient, db_session: Session) -> None:
    root = create_collection(session=db_session, collection_name="root")

    response = test_client.post(
        f"/api/v1/collections/{root.collection_id}/mcap_components",
        json={"components": [["front", "video_frame"]]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": "Can only create group components for collections of type GROUP."
    }


def test_v1_create_mcap_components__duplicate_name(
    test_client: TestClient, db_session: Session
) -> None:
    group = create_collection(
        session=db_session, collection_name="group", sample_type=SampleType.GROUP
    )

    response = test_client.post(
        f"/api/v1/collections/{group.collection_id}/mcap_components",
        json={"components": [["front", "video_frame"], ["front", "point_cloud"]]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Duplicate component name 'front' in group components."}


def test_v1_create_mcap_components__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/mcap_components",
        json={"components": [["front", "video_frame"]]},
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'collection.create' is not allowed."}


def test_v1_read_mcap_components(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.MCAP), ("pcl_front", SampleType.MCAP)],
    )
    # Reverse insertion order, so that the response must follow the group component order.
    mcap_group_component_definition_resolver.create(
        session=db_session,
        collection_id=components["pcl_front"].collection_id,
        mcap_data_type=McapDataType.POINT_CLOUD,
    )
    mcap_group_component_definition_resolver.create(
        session=db_session,
        collection_id=components["front"].collection_id,
        mcap_data_type=McapDataType.VIDEO_FRAME,
        channel_id=7,
        frame_id="cam_front",
    )

    response = test_client.get(f"/api/v1/collections/{group.collection_id}/mcap_components")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [
        {
            "name": "front",
            "collection_id": str(components["front"].collection_id),
            "mcap_data_type": "video_frame",
            "channel_id": 7,
            "frame_id": "cam_front",
        },
        {
            "name": "pcl_front",
            "collection_id": str(components["pcl_front"].collection_id),
            "mcap_data_type": "point_cloud",
            "channel_id": None,
            "frame_id": None,
        },
    ]


def test_v1_read_mcap_components__not_found(test_client: TestClient) -> None:
    collection_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.get(f"/api/v1/collections/{collection_id}/mcap_components")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_read_mcap_components__not_group(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.MCAP)

    response = test_client.get(f"/api/v1/collections/{collection.collection_id}/mcap_components")

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_v1_update_mcap_definition(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.MCAP)],
    )
    collection_id = components["front"].collection_id
    mcap_group_component_definition_resolver.create(
        session=db_session, collection_id=collection_id, mcap_data_type=McapDataType.VIDEO_FRAME
    )

    response = test_client.post(
        f"/api/v1/collections/{collection_id}:updateMcapDefinition",
        json={"channel_id": 7, "frame_id": "cam_front"},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    definition = mcap_group_component_definition_resolver.get_components_by_group_collection_id(
        session=db_session, group_collection_id=group.collection_id
    )[0]
    assert (definition.channel_id, definition.frame_id) == (7, "cam_front")


def test_v1_update_mcap_definition__without_definition(test_client: TestClient) -> None:
    collection_id = uuid4()

    response = test_client.post(
        f"/api/v1/collections/{collection_id}:updateMcapDefinition", json={"channel_id": 7}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": (
            f"McapGroupComponentDefinition with collection_id '{collection_id}' does not exist."
        )
    }


def test_v1_update_mcap_definition__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid4()}:updateMcapDefinition", json={"channel_id": 7}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'collection.update' is not allowed."}
