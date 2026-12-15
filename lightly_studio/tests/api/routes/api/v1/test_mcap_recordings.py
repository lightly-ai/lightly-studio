from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_FORBIDDEN,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.dynamic_transform import DynamicTransformTable
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.resolvers import (
    collection_resolver,
    mcap_group_component_definition_resolver,
    recording_resolver,
    sensor_calibration_resolver,
    static_transform_resolver,
)
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection

CAMERA_MATRIX = [600.0, 0.0, 320.0, 0.0, 600.0, 240.0, 0.0, 0.0, 1.0]
TRANSFORM = {
    "parent": "base_link",
    "child": "lidar",
    "qx": 0.0,
    "qy": 0.0,
    "qz": 0.0,
    "qw": 1.0,
    "tx": 1.0,
    "ty": 2.0,
    "tz": 3.0,
}


def test_v1_add_sensor_calibrations(test_client: TestClient, db_session: Session) -> None:
    recording_id = _create_recording_id(session=db_session)
    front_id = _create_video_frame_collection_id(session=db_session)

    response = test_client.post(
        "/api/v1/sensor_calibrations:add",
        json={
            "sensor_calibrations": [
                {
                    "recording_id": str(recording_id),
                    "collection_id": str(front_id),
                    "width": 640,
                    "height": 480,
                    "k": CAMERA_MATRIX,
                }
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_CREATED
    calibrations = sensor_calibration_resolver.get_all_by_recording_id(
        session=db_session, recording_id=recording_id
    )
    assert response.json() == {
        "sensor_calibration_ids": [str(calibrations[0].sensor_calibration_id)]
    }
    assert (calibrations[0].collection_id, calibrations[0].k) == (front_id, CAMERA_MATRIX)


def test_v1_add_sensor_calibrations__empty(test_client: TestClient) -> None:
    response = test_client.post("/api/v1/sensor_calibrations:add", json={"sensor_calibrations": []})

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "rows must be non-empty."}


def test_v1_add_static_transforms(test_client: TestClient, db_session: Session) -> None:
    recording_id = _create_recording_id(session=db_session)

    response = test_client.post(
        "/api/v1/static_transforms:add",
        json={"static_transforms": [{**TRANSFORM, "recording_id": str(recording_id)}]},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    rows = static_transform_resolver.get_all_by_recording_id(
        session=db_session, recording_id=recording_id
    )
    assert response.json() == {"static_transform_ids": [str(rows[0].static_transform_id)]}
    assert (rows[0].parent, rows[0].child) == ("base_link", "lidar")


def test_v1_add_static_transforms__unknown_recording(test_client: TestClient) -> None:
    recording_id = uuid4()

    response = test_client.post(
        "/api/v1/static_transforms:add",
        json={"static_transforms": [{**TRANSFORM, "recording_id": str(recording_id)}]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Recording with id {recording_id} not found."}


def test_v1_add_dynamic_transforms(test_client: TestClient, db_session: Session) -> None:
    recording_id = _create_recording_id(session=db_session)

    response = test_client.post(
        "/api/v1/dynamic_transforms:add",
        json={
            "dynamic_transforms": [
                {**TRANSFORM, "timestamp_ns": 1_000, "recording_id": str(recording_id)}
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_CREATED
    rows = db_session.exec(select(DynamicTransformTable)).all()
    assert response.json() == {"dynamic_transform_ids": [str(rows[0].dynamic_transform_id)]}
    assert [(row.recording_id, row.parent, row.timestamp_ns) for row in rows] == [
        (recording_id, "base_link", 1_000)
    ]


def test_v1_add_dynamic_transforms__empty_frame_id(
    test_client: TestClient, db_session: Session
) -> None:
    recording_id = _create_recording_id(session=db_session)

    response = test_client.post(
        "/api/v1/dynamic_transforms:add",
        json={
            "dynamic_transforms": [
                {
                    **TRANSFORM,
                    "parent": " ",
                    "timestamp_ns": 1_000,
                    "recording_id": str(recording_id),
                }
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "parent must be non-empty."}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/v1/sensor_calibrations:add", {"sensor_calibrations": []}),
        ("/api/v1/static_transforms:add", {"static_transforms": []}),
        ("/api/v1/dynamic_transforms:add", {"dynamic_transforms": []}),
    ],
)
def test_v1_mcap_recording_routes__forbidden(
    test_client: TestClient, path: str, body: dict[str, list[object]]
) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(path, json=body)

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sample.create' is not allowed."}


def _create_recording_id(session: Session) -> UUID:
    collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
    return recording_resolver.create(
        session=session,
        dataset_id=collection.dataset_id,
        uri="/data/perception.mcap",
        format_=RecordingFormat.MCAP,
    )


def _create_video_frame_collection_id(session: Session) -> UUID:
    group = create_collection(session=session, sample_type=SampleType.GROUP)
    components = collection_resolver.create_group_components(
        session=session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.MCAP)],
    )
    collection_id = components["front"].collection_id
    mcap_group_component_definition_resolver.create(
        session=session, collection_id=collection_id, mcap_data_type=McapDataType.VIDEO_FRAME
    )
    return collection_id
