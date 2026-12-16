"""Tests for image media streaming endpoints."""

from __future__ import annotations

from pathlib import Path

import cv2
import fsspec
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image as PILImage
from pytest_mock import MockerFixture
from sqlmodel import Session

import lightly_studio.utils.executor as executor_module
from lightly_studio.analytics import tracking
from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND
from lightly_studio.models.collection import SampleType
from tests.helpers_resolvers import create_collection, create_image


def test_stream_image_raw_returns_original_content_type(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test that raw image requests keep the original file bytes and content type."""
    image_path = tmp_path / "test_image.png"
    PILImage.new("RGB", (320, 240), color="red").save(image_path)

    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=str(image_path),
        width=320,
        height=240,
    )

    response = media_test_client.get(f"/images/sample/{image.sample_id}")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_stream_image_high_returns_jpeg_with_resized_bounds(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test that high quality requests resize and encode as JPEG."""
    image_path = tmp_path / "test_image.png"
    PILImage.new("RGB", (400, 200), color="blue").save(image_path)

    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=str(image_path),
        width=400,
        height=200,
    )

    response = media_test_client.get(
        f"/images/sample/{image.sample_id}",
        params={"quality": "high", "max_width": 100, "max_height": 100},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content.startswith(b"\xff\xd8\xff")

    decoded = cv2.imdecode(np.frombuffer(response.content, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded is not None
    assert decoded.shape[1] == 100
    assert decoded.shape[0] == 50


def test_stream_image_high_does_not_upscale_small_images(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test that high quality requests do not upscale small images."""
    image_path = tmp_path / "small_image.png"
    PILImage.new("RGB", (40, 20), color="green").save(image_path)

    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=str(image_path),
        width=40,
        height=20,
    )

    response = media_test_client.get(
        f"/images/sample/{image.sample_id}",
        params={"quality": "high", "max_width": 200, "max_height": 200},
    )

    decoded = cv2.imdecode(np.frombuffer(response.content, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded is not None
    assert decoded.shape[1] == 40
    assert decoded.shape[0] == 20


def test_stream_image_high_requires_bounds(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test that transformed thumbnails require at least one bound."""
    image_path = tmp_path / "test_image.png"
    PILImage.new("RGB", (320, 240), color="red").save(image_path)

    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=str(image_path),
        width=320,
        height=240,
    )

    response = media_test_client.get(
        f"/images/sample/{image.sample_id}",
        params={"quality": "high"},
    )

    assert response.status_code == 400


def test_stream_image_sample_not_found(
    media_test_client: TestClient,
) -> None:
    """Test that a missing sample ID returns 404."""
    response = media_test_client.get("/images/sample/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404


def test_stream_image_file_not_found(
    media_test_client: TestClient,
    db_session: Session,
) -> None:
    """Test that a sample pointing to a missing file returns 404."""
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs="/nonexistent/path/image.png",
        width=100,
        height=100,
    )

    response = media_test_client.get(f"/images/sample/{image.sample_id}")

    assert response.status_code == 404


def test_stream_image_access_error_without_strerror(
    media_test_client: TestClient,
    db_session: Session,
    mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that an OSError without strerror logs its message and returns only its class name."""
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs="s3://bucket/image.png",
        width=100,
        height=100,
    )
    mocker.patch.object(
        fsspec.core,
        "url_to_fs",
        side_effect=OSError(
            "SSL validation failed for https://minio:9000/bucket [SSL: CERTIFICATE_VERIFY_FAILED]"
        ),
    )

    response = media_test_client.get(f"/images/sample/{image.sample_id}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Error accessing file s3://bucket/image.png: OSError"
    assert "https://minio:9000" in caplog.text


def test_stream_image_http_server_denies_access(
    media_test_client: TestClient,
    db_session: Session,
    mocker: MockerFixture,
    forbidden_media_url: str,
) -> None:
    """Test that an HTTP error returns 404 and does not send the URL to error tracking."""
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=forbidden_media_url,
    )

    response = media_test_client.get(f"/images/sample/{image.sample_id}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    mock_track_exception.assert_not_called()


def test_get_media_executor_has_workers() -> None:
    """Test get_media_executor creates an executor with at least one worker."""
    executor_module._executors.clear()

    executor = executor_module.get_media_executor("image_thumbnail")

    assert executor is not None
    assert executor._max_workers >= 1
