from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_ACCEPTED,
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
)
from lightly_studio.jobs import job_runner
from lightly_studio.models.collection import SampleType
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection, create_image
from tests.resolvers.video.helpers import VideoStub, create_video


def test_v1_add_images_from_path(
    test_client: TestClient, mocker: MockerFixture, tmp_path: Path
) -> None:
    collection_id = uuid.uuid4()
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:addImagesFromPath",
        json={"path": str(tmp_path), "tag_depth": 1},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="add_images_from_path",
        job_input={
            "path": str(tmp_path),
            "allowed_extensions": None,
            "embed": True,
            "tag_depth": 1,
            "limit": None,
            "collection_id": str(collection_id),
        },
    )


def test_v1_add_images_from_path__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:addImagesFromPath", json={"path": "/images"}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sample.create' is not allowed."}


def test_v1_add_videos_from_path(
    test_client: TestClient, mocker: MockerFixture, tmp_path: Path
) -> None:
    collection_id = uuid.uuid4()
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:addVideosFromPath",
        json={"path": str(tmp_path), "target_fps": 2.5},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="add_videos_from_path",
        job_input={
            "path": str(tmp_path),
            "allowed_extensions": None,
            "num_decode_threads": None,
            "embed": True,
            "embed_frames": True,
            "target_fps": 2.5,
            "limit": None,
            "use_hardware_decoder": True,
            "collection_id": str(collection_id),
        },
    )


def test_v1_add_videos_from_path__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:addVideosFromPath", json={"path": "/videos"}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sample.create' is not allowed."}


def test_v1_add_mcaps_from_path(
    test_client: TestClient, mocker: MockerFixture, tmp_path: Path
) -> None:
    collection_id = uuid.uuid4()
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    component = {
        "name": "lidar",
        "mcap_data_type": "point_cloud",
        "topic": "/lidar/points",
        "camera_info_topic": None,
        "frame_id": "lidar_frame",
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:addMcapsFromPath",
        json={
            "path": str(tmp_path),
            "sync_component": "lidar",
            "components": [component],
            "sync_rule": {"kind": "closest", "max_diff_ns": 10},
        },
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="add_mcaps_from_path",
        job_input={
            "path": str(tmp_path),
            "sync_component": "lidar",
            "components": [component],
            "sync_rule": {"kind": "closest", "max_diff_ns": 10},
            "limit": None,
            "reference_frame_ids": None,
            "embed": True,
            "collection_id": str(collection_id),
        },
    )


def test_v1_add_mcaps_from_path__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:addMcapsFromPath",
        json={
            "path": "/recordings",
            "sync_component": "lidar",
            "components": [],
            "sync_rule": {"kind": "closest"},
        },
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sample.create' is not allowed."}


def test_v1_add_images(test_client: TestClient, mocker: MockerFixture) -> None:
    collection_id = uuid.uuid4()
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    image = {"file_name": "a.jpg", "file_path_abs": "/images/a.jpg", "width": 4, "height": 3}

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:addImages", json={"images": [image]}
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="add_images",
        job_input={"images": [image], "collection_id": str(collection_id)},
    )


def test_v1_add_images__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:addImages", json={"images": []}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sample.create' is not allowed."}


def test_v1_add_videos(test_client: TestClient, mocker: MockerFixture) -> None:
    collection_id = uuid.uuid4()
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:addVideos",
        json={"paths": ["/videos/a.mp4"], "embed_frames": False},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="add_videos",
        job_input={
            "paths": ["/videos/a.mp4"],
            "embed_frames": False,
            "target_fps": None,
            "collection_id": str(collection_id),
        },
    )


def test_v1_add_videos__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:addVideos",
        json={"paths": [], "embed_frames": False},
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sample.create' is not allowed."}


def test_v1_embed_images(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    sample_id = create_image(session=db_session, collection_id=collection_id).sample_id
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:embedImages",
        json={"sample_ids": [str(sample_id)]},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="embed_images",
        job_input={"sample_ids": [str(sample_id)], "collection_id": str(collection_id)},
    )


def test_v1_embed_images__sample_of_other_collection(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    other_collection_id = create_collection(session=db_session).collection_id
    sample_id = create_image(session=db_session, collection_id=other_collection_id).sample_id
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:embedImages",
        json={"sample_ids": [str(sample_id)]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": f"A sample does not exist or is not in collection {collection_id}."
    }
    runner.submit.assert_not_called()


def test_v1_embed_images__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:embedImages", json={"sample_ids": []}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'embedding.write' is not allowed."}


def test_v1_embed_videos(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    sample_id = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub()
    ).sample_id
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:embedVideos",
        json={"sample_ids": [str(sample_id)]},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="embed_videos",
        job_input={"sample_ids": [str(sample_id)], "collection_id": str(collection_id)},
    )


def test_v1_embed_videos__unknown_sample(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:embedVideos",
        json={"sample_ids": [str(uuid.uuid4())]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_v1_embed_videos__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:embedVideos", json={"sample_ids": []}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'embedding.write' is not allowed."}


def test_v1_embed_annotations(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:embedAnnotations", json={}
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once_with(
        job_name="embed_annotations", job_input={"collection_id": str(collection_id)}
    )


def test_v1_embed_annotations__not_an_annotation_collection(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.IMAGE
    ).collection_id
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:embedAnnotations", json={}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": f"Collection with id {collection_id} is having sample type 'image', "
        "expected 'annotation'."
    }
    runner.submit.assert_not_called()


def test_v1_embed_annotations__unknown_collection(
    test_client: TestClient, mocker: MockerFixture
) -> None:
    collection_id = uuid.uuid4()
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:embedAnnotations", json={}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Collection with id {collection_id} not found."}
    runner.submit.assert_not_called()


def test_v1_embed_annotations__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/samples:embedAnnotations", json={}
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'embedding.write' is not allowed."}
