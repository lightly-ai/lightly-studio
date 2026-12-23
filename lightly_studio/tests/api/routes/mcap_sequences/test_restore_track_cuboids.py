"""Tests for the restore-track-cuboids route."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from pytest_mock import MockerFixture

from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot
from lightly_studio.services import recording_service

_SNAPSHOT = TrackCuboidSnapshot(
    annotation_id=uuid.UUID("6f1c7c52-35b4-4cc2-9d4e-0f3c1c2f1a10"),
    seq_number=1,
    cuboid=Cuboid3DCreate(
        frame_id="odom",
        px=1.0,
        py=2.0,
        pz=3.0,
        qx=0.0,
        qy=0.0,
        qz=0.0,
        qw=1.0,
        sx=4.0,
        sy=2.0,
        sz=1.5,
        interpolated=True,
    ),
)


def test_restore_track_cuboids(test_client: TestClient, mocker: MockerFixture) -> None:
    dataset_id, sequence_id, track_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    annotation_source_id = uuid.uuid4()
    service = mocker.patch.object(recording_service, "restore_track_cuboids", return_value=1)

    response = test_client.post(
        f"/datasets/{dataset_id}/mcap-sequences/{sequence_id}/tracks/{track_id}/restore-cuboids",
        json={
            "annotation_source_id": str(annotation_source_id),
            "cuboids": [_SNAPSHOT.model_dump(mode="json")],
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"restored_count": 1}
    service.assert_called_once_with(
        session=mocker.ANY,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        track_id=track_id,
        annotation_source_id=annotation_source_id,
        cuboids=[_SNAPSHOT],
    )


def test_restore_track_cuboids__not_found(test_client: TestClient, mocker: MockerFixture) -> None:
    mocker.patch.object(recording_service, "restore_track_cuboids", return_value=None)

    response = test_client.post(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/{uuid.uuid4()}/tracks/{uuid.uuid4()}"
        "/restore-cuboids",
        json={"annotation_source_id": str(uuid.uuid4()), "cuboids": []},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
