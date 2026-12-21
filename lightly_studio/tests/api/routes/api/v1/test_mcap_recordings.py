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
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.dynamic_transform import DynamicTransformTable
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.models.sequence import SampleSequenceLinkCreate
from lightly_studio.resolvers import (
    collection_resolver,
    mcap_group_component_definition_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sensor_calibration_resolver,
    sequence_resolver,
    static_transform_resolver,
)
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection, create_groups

# A fixed ID keeps the test IDs the same in each pytest-xdist worker.
UNKNOWN_SEQUENCE_ID = UUID("00000000-0000-0000-0000-000000000001")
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


def test_v1_add_sequence_samples(test_client: TestClient, db_session: Session) -> None:
    sequence_sample_id = _create_sequence_sample_id(session=db_session)
    _, group_ids = create_groups(session=db_session, count=2)

    response = test_client.post(
        f"/api/v1/sequences/{sequence_sample_id}/samples:add",
        json={
            "links": [
                {"sample_id": str(group_ids[0]), "seq_number": 0, "timestamp_ns": 100},
                {"sample_id": str(group_ids[1]), "seq_number": 1},
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    links = sequence_resolver.get_sample_links(
        session=db_session, sequence_sample_id=sequence_sample_id
    )
    assert [(link.sample_id, link.seq_number, link.timestamp_ns) for link in links] == [
        (group_ids[0], 0, 100),
        (group_ids[1], 1, None),
    ]


def test_v1_add_sequence_samples__negative_seq_number(
    test_client: TestClient, db_session: Session
) -> None:
    sequence_sample_id = _create_sequence_sample_id(session=db_session)
    _, group_ids = create_groups(session=db_session, count=1)

    response = test_client.post(
        f"/api/v1/sequences/{sequence_sample_id}/samples:add",
        json={"links": [{"sample_id": str(group_ids[0]), "seq_number": -1}]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "seq_number must not be negative, got -1."}


def test_v1_create_recording(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)

    response = test_client.post(
        f"/api/v1/datasets/{collection.dataset_id}/recordings",
        json={"uri": " /data/drive.mcap ", "format": "mcap"},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    recording_id = UUID(response.json()["recording_id"])
    assert response.json() == {
        "recording_id": str(recording_id),
        "dataset_id": str(collection.dataset_id),
        "format": "mcap",
        "uri": "/data/drive.mcap",
        "reference_frame_ids": [],
    }
    assert recording_resolver.get_by_id(session=db_session, recording_id=recording_id) is not None


@pytest.mark.parametrize("uri", ["   ", "http://host/drive.mcap", "/data/drive.txt"])
def test_v1_create_recording__rejected_uri(
    test_client: TestClient, db_session: Session, uri: str
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)

    response = test_client.post(
        f"/api/v1/datasets/{collection.dataset_id}/recordings",
        json={"uri": uri, "format": "mcap"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": "The URI is not an MCAP file on the server or in a cloud bucket."
    }


def test_v1_create_mcap_sequence(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/data/drive.mcap",
        format_=RecordingFormat.MCAP,
    )

    response = test_client.post(
        f"/api/v1/collections/{collection.collection_id}/mcap_sequences",
        json={"recording_id": str(recording_id)},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    sample_id = UUID(response.json()["sample_id"])
    sequence = mcap_group_sequence_resolver.get_by_id(session=db_session, sample_id=sample_id)
    assert sequence is not None
    assert sequence.recording_id == recording_id


def test_v1_create_mcap_sequence__unknown_recording(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    recording_id = uuid4()

    response = test_client.post(
        f"/api/v1/collections/{collection.collection_id}/mcap_sequences",
        json={"recording_id": str(recording_id)},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Recording with id {recording_id} not found."}


def test_v1_read_mcap_sequences(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/data/drive.mcap",
        format_=RecordingFormat.MCAP,
    )
    sequence_sample_id = mcap_group_sequence_resolver.create(
        session=db_session, collection_id=collection.collection_id, recording_id=recording_id
    )
    # This sequence is in another dataset.
    _create_sequence_sample_id(session=db_session)

    response = test_client.get(f"/api/v1/datasets/{collection.dataset_id}/mcap_sequences")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [
        {
            "sample_id": str(sequence_sample_id),
            "recording_id": str(recording_id),
            "uri": "/data/drive.mcap",
        }
    ]


def test_v1_read_mcap_sequences__dataset_not_found(test_client: TestClient) -> None:
    dataset_id = uuid4()

    response = test_client.get(f"/api/v1/datasets/{dataset_id}/mcap_sequences")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Dataset with ID {dataset_id} not found."}


def test_v1_read_sequence_samples(test_client: TestClient, db_session: Session) -> None:
    sequence_sample_id = _create_sequence_sample_id(session=db_session)
    _, group_ids = create_groups(session=db_session, count=3)
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=sequence_sample_id,
        links=[
            SampleSequenceLinkCreate(sample_id=group_ids[0], seq_number=1),
            SampleSequenceLinkCreate(sample_id=group_ids[1], seq_number=0, timestamp_ns=100),
        ],
    )
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=_create_sequence_sample_id(session=db_session),
        links=[SampleSequenceLinkCreate(sample_id=group_ids[2], seq_number=0)],
    )

    response = test_client.get(f"/api/v1/sequences/{sequence_sample_id}/samples")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [
        {"sample_id": str(group_ids[1]), "seq_number": 0, "timestamp_ns": 100},
        {"sample_id": str(group_ids[0]), "seq_number": 1, "timestamp_ns": None},
    ]


def test_v1_read_sequence_samples__sequence_not_found(test_client: TestClient) -> None:
    response = test_client.get(f"/api/v1/sequences/{UNKNOWN_SEQUENCE_ID}/samples")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Sequence with ID {UNKNOWN_SEQUENCE_ID} not found."}


def test_v1_read_recording(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/data/drive.mcap",
        format_=RecordingFormat.MCAP,
    )
    recording_resolver.set_reference_frame_ids(
        session=db_session, recording_id=recording_id, frame_ids=["map", "base_link"]
    )
    # This recording is not requested.
    _create_recording_id(session=db_session)

    response = test_client.get(f"/api/v1/recordings/{recording_id}")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "recording_id": str(recording_id),
        "dataset_id": str(collection.dataset_id),
        "format": "mcap",
        "uri": "/data/drive.mcap",
        "reference_frame_ids": ["map", "base_link"],
    }


def test_v1_read_recording__not_found(test_client: TestClient) -> None:
    recording_id = uuid4()

    response = test_client.get(f"/api/v1/recordings/{recording_id}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Recording with ID {recording_id} not found."}


def test_v1_set_reference_frames(test_client: TestClient, db_session: Session) -> None:
    recording_id = _create_recording_id(session=db_session)

    response = test_client.post(
        f"/api/v1/recordings/{recording_id}:setReferenceFrames",
        json={"reference_frame_ids": ["map", "base_link"]},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    recording = recording_resolver.get_by_id(session=db_session, recording_id=recording_id)
    assert recording is not None
    assert recording.reference_frame_ids == ["map", "base_link"]


def test_v1_set_reference_frames__not_found(test_client: TestClient) -> None:
    recording_id = uuid4()

    response = test_client.post(
        f"/api/v1/recordings/{recording_id}:setReferenceFrames",
        json={"reference_frame_ids": ["map"]},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Recording with ID {recording_id} not found."}


@pytest.mark.parametrize(
    ("frame_ids", "error"),
    [
        (["map", "map"], "Reference frame 'map' is listed more than once."),
        ([""], "A reference frame id is empty."),
    ],
)
def test_v1_set_reference_frames__invalid_frame_ids(
    test_client: TestClient, db_session: Session, frame_ids: list[str], error: str
) -> None:
    recording_id = _create_recording_id(session=db_session)

    response = test_client.post(
        f"/api/v1/recordings/{recording_id}:setReferenceFrames",
        json={"reference_frame_ids": frame_ids},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": error}


def test_v1_set_reference_frames__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/recordings/{uuid4()}:setReferenceFrames",
        json={"reference_frame_ids": ["map"]},
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'collection.update' is not allowed."}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/v1/sensor_calibrations:add", {"sensor_calibrations": []}),
        ("/api/v1/static_transforms:add", {"static_transforms": []}),
        ("/api/v1/dynamic_transforms:add", {"dynamic_transforms": []}),
        (f"/api/v1/sequences/{UNKNOWN_SEQUENCE_ID}/samples:add", {"links": []}),
        (
            f"/api/v1/datasets/{UNKNOWN_SEQUENCE_ID}/recordings",
            {"uri": "/data/drive.mcap", "format": "mcap"},
        ),
        (
            f"/api/v1/collections/{UNKNOWN_SEQUENCE_ID}/mcap_sequences",
            {"recording_id": str(UNKNOWN_SEQUENCE_ID)},
        ),
    ],
)
def test_v1_mcap_recording_routes__forbidden(
    test_client: TestClient, path: str, body: dict[str, object]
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


def _create_sequence_sample_id(session: Session) -> UUID:
    collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=session,
        dataset_id=collection.dataset_id,
        uri="/data/perception.mcap",
        format_=RecordingFormat.MCAP,
    )
    return mcap_group_sequence_resolver.create(
        session=session, collection_id=collection.collection_id, recording_id=recording_id
    )
