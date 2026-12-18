"""Tests for the apply-track-dimensions route."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from pytest_mock import MockerFixture

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.mcap_sequence_tracks import TrackCuboidSnapshot, TrackDimensionsView
from lightly_studio.services import recording_service


def _cuboid(size_x: float) -> Cuboid3DCreate:
    return Cuboid3DCreate(
        frame_id="odom",
        px=0.0,
        py=0.0,
        pz=0.0,
        qx=0.0,
        qy=0.0,
        qz=0.0,
        qw=1.0,
        sx=size_x,
        sy=2.0,
        sz=1.5,
    )


def _body(source_annotation_id: uuid.UUID, annotation_source_id: uuid.UUID) -> dict[str, str]:
    return {
        "source_annotation_id": str(source_annotation_id),
        "annotation_source_id": str(annotation_source_id),
    }


def test_apply_track_dimensions(test_client: TestClient, mocker: MockerFixture) -> None:
    dataset_id, sequence_id, track_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    source_annotation_id, annotation_source_id = uuid.uuid4(), uuid.uuid4()
    annotation_id = uuid.uuid4()
    view = TrackDimensionsView(
        changed_count=1,
        before=[
            TrackCuboidSnapshot(
                annotation_id=annotation_id, seq_number=0, cuboid=_cuboid(size_x=4.0)
            )
        ],
        after=[
            TrackCuboidSnapshot(
                annotation_id=annotation_id, seq_number=0, cuboid=_cuboid(size_x=6.0)
            )
        ],
    )
    service = mocker.patch.object(recording_service, "apply_track_dimensions", return_value=view)

    response = test_client.post(
        f"/datasets/{dataset_id}/mcap-sequences/{sequence_id}/tracks/{track_id}/apply-dimensions",
        json=_body(source_annotation_id, annotation_source_id),
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == view.model_dump(mode="json")
    service.assert_called_once_with(
        session=mocker.ANY,
        dataset_id=dataset_id,
        sequence_id=sequence_id,
        track_id=track_id,
        source_annotation_id=source_annotation_id,
        annotation_source_id=annotation_source_id,
    )


def test_apply_track_dimensions__not_found(test_client: TestClient, mocker: MockerFixture) -> None:
    mocker.patch.object(recording_service, "apply_track_dimensions", return_value=None)

    response = test_client.post(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/{uuid.uuid4()}/tracks/{uuid.uuid4()}"
        "/apply-dimensions",
        json=_body(uuid.uuid4(), uuid.uuid4()),
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_apply_track_dimensions__source_cuboid_not_in_track(
    test_client: TestClient, mocker: MockerFixture
) -> None:
    message = "The source cuboid is not part of the track in this sequence."
    mocker.patch.object(
        recording_service, "apply_track_dimensions", side_effect=ValueError(message)
    )

    response = test_client.post(
        f"/datasets/{uuid.uuid4()}/mcap-sequences/{uuid.uuid4()}/tracks/{uuid.uuid4()}"
        "/apply-dimensions",
        json=_body(uuid.uuid4(), uuid.uuid4()),
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": message}
