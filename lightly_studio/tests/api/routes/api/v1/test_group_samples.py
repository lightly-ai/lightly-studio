from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_FORBIDDEN,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    collection_resolver,
    group_resolver,
    image_resolver,
    video_resolver,
)
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import create_video_file


def test_v1_add_group_samples(test_client: TestClient, db_session: Session, tmp_path: Path) -> None:
    group_collection_id = _create_group_collection_id(session=db_session)
    image_path = tmp_path / "front.jpg"
    Image.new(mode="RGB", size=(10, 10)).save(image_path)

    response = test_client.post(
        f"/api/v1/collections/{group_collection_id}/group_samples:add",
        json={
            "groups": [
                {"front": {"kind": "image", "sample": {"path": str(image_path)}}},
                {},
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_CREATED
    group_sample_ids = [UUID(value) for value in response.json()["group_sample_ids"]]
    assert len(group_sample_ids) == 2
    front = group_resolver.get_group_components_as_dict(
        session=db_session, sample_id=group_sample_ids[0]
    )["front"]
    assert front is not None
    image = image_resolver.get_by_id(session=db_session, sample_id=front.sample_id)
    assert image is not None
    assert image.file_name == "front.jpg"
    empty = group_resolver.get_group_components_as_dict(
        session=db_session, sample_id=group_sample_ids[1]
    )
    assert empty == {"front": None}


def test_v1_add_group_samples__video(
    test_client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    group_collection_id = _create_group_collection_id(
        session=db_session, sample_type=SampleType.VIDEO
    )
    video_path = tmp_path / "front.mp4"
    create_video_file(output_path=video_path, width=16, height=16, num_frames=2)

    response = test_client.post(
        f"/api/v1/collections/{group_collection_id}/group_samples:add",
        json={"groups": [{"front": {"kind": "video", "sample": {"path": str(video_path)}}}]},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    front = group_resolver.get_group_components_as_dict(
        session=db_session, sample_id=UUID(response.json()["group_sample_ids"][0])
    )["front"]
    assert front is not None
    video = video_resolver.get_by_id(session=db_session, sample_id=front.sample_id)
    assert video is not None
    assert video.file_name == "front.mp4"


def test_v1_add_group_samples__wrong_sample_type(
    test_client: TestClient, db_session: Session
) -> None:
    group_collection_id = _create_group_collection_id(session=db_session)

    response = test_client.post(
        f"/api/v1/collections/{group_collection_id}/group_samples:add",
        json={
            "groups": [
                {
                    "front": {
                        "kind": "mcap",
                        "sample": {"channel_id": 3, "log_time_ns": 1, "capture_timestamp_ns": 1},
                    }
                }
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": "Component 'front' expects samples of type 'IMAGE', but got samples of type "
        "'MCAP'."
    }


def test_v1_add_group_samples__missing_image(
    test_client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    group_collection_id = _create_group_collection_id(session=db_session)
    image_path = tmp_path / "missing.jpg"

    response = test_client.post(
        f"/api/v1/collections/{group_collection_id}/group_samples:add",
        json={"groups": [{"front": {"kind": "image", "sample": {"path": str(image_path)}}}]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "All 1 attempted input files failed (1 missing, 0 broken)."}


@pytest.mark.parametrize(
    ("kind", "path", "error"),
    [
        (
            "image",
            "http://host/a.png",
            "The file of component 'front' is not on the server or in a cloud bucket.",
        ),
        # FFmpeg decodes a `.txt` file as a video.
        (
            "video",
            "/secret.txt",
            "The file of component 'front' is not a video on the server or in a cloud bucket.",
        ),
    ],
)
def test_v1_add_group_samples__path_not_allowed(
    test_client: TestClient, db_session: Session, kind: str, path: str, error: str
) -> None:
    group_collection_id = _create_group_collection_id(session=db_session)

    response = test_client.post(
        f"/api/v1/collections/{group_collection_id}/group_samples:add",
        json={"groups": [{"front": {"kind": kind, "sample": {"path": path}}}]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": error}


def test_v1_add_group_samples__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid4()}/group_samples:add", json={"groups": []}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sample.create' is not allowed."}


def _create_group_collection_id(
    session: Session, sample_type: SampleType = SampleType.IMAGE
) -> UUID:
    group = create_collection(session=session, sample_type=SampleType.GROUP)
    collection_resolver.create_group_components(
        session=session,
        parent_collection_id=group.collection_id,
        components=[("front", sample_type)],
    )
    return group.collection_id
