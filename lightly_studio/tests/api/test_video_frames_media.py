"""Tests for video frames media streaming endpoints."""

from __future__ import annotations

import uuid
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

import lightly_studio.utils.executor as executor_module
from lightly_studio.analytics import tracking
from lightly_studio.api.routes.api.status import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_NOT_FOUND
from lightly_studio.models.collection import SampleType
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import VideoStub, create_video_file, create_video_with_frames


def test_stream_frame_png_format(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test that stream_frame returns PNG format by default (quality=raw)."""
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    # Create a temporary video file
    video_path = create_video_file(
        output_path=tmp_path / "test_video.mp4",
        width=320,
        height=240,
        num_frames=5,
        fps=1,
    )

    # Create video with frames in database
    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(
            path=str(video_path),
            width=320,
            height=240,
            duration_s=5.0,
            fps=1.0,
        ),
    )

    frame_sample_id = video_with_frames.frame_sample_ids[0]

    response = media_test_client.get(f"/frames/media/{frame_sample_id}")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert "Cache-Control" in response.headers
    assert "Content-Length" in response.headers

    # Verify it's a valid PNG (starts with PNG signature)
    image_data = response.content
    assert image_data.startswith(b"\x89PNG\r\n\x1a\n")


def test_stream_frame_high_returns_resized_jpeg(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test that high quality frame requests resize and encode as JPEG."""
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    video_path = create_video_file(
        output_path=tmp_path / "test_video.mp4",
        width=320,
        height=240,
        num_frames=5,
        fps=1,
    )

    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(
            path=str(video_path),
            width=320,
            height=240,
            duration_s=5.0,
            fps=1.0,
        ),
    )

    response = media_test_client.get(
        f"/frames/media/{video_with_frames.frame_sample_ids[0]}",
        params={"quality": "high", "max_width": 80, "max_height": 80},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"

    decoded = cv2.imdecode(np.frombuffer(response.content, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded is not None
    assert decoded.shape[1] == 80
    assert decoded.shape[0] == 60


def test_stream_frame_high_requires_bounds(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test that quality=high without bounds returns 400."""
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    video_path = create_video_file(
        output_path=tmp_path / "test_video.mp4",
        width=320,
        height=240,
        num_frames=5,
        fps=1,
    )

    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(
            path=str(video_path),
            width=320,
            height=240,
            duration_s=5.0,
            fps=1.0,
        ),
    )

    response = media_test_client.get(
        f"/frames/media/{video_with_frames.frame_sample_ids[0]}",
        params={"quality": "high"},
    )

    assert response.status_code == 400


def test_stream_frame__unknown_frame(media_test_client: TestClient) -> None:
    response = media_test_client.get(f"/frames/media/{uuid.uuid4()}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_stream_frame__missing_video_file(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
    mocker: MockerFixture,
) -> None:
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path=str(tmp_path / "missing.mp4"), duration_s=1.0, fps=1.0),
    )

    response = media_test_client.get(f"/frames/media/{video_with_frames.frame_sample_ids[0]}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    mock_track_exception.assert_not_called()


def test_stream_frame__http_server_denies_access(
    media_test_client: TestClient,
    db_session: Session,
    mocker: MockerFixture,
    forbidden_media_url: str,
) -> None:
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path=forbidden_media_url, duration_s=1.0, fps=1.0),
    )

    response = media_test_client.get(f"/frames/media/{video_with_frames.frame_sample_ids[0]}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    mock_track_exception.assert_not_called()


def test_stream_frame__broken_video_file(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
    mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    mock_track_exception = mocker.patch.object(tracking, "track_exception")
    video_path = tmp_path / "broken.mp4"
    video_path.write_bytes(b"This is not a video.")
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path=str(video_path), duration_s=1.0, fps=1.0),
    )

    response = media_test_client.get(f"/frames/media/{video_with_frames.frame_sample_ids[0]}")

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json()["error"] == (
        "The video frame could not be decoded: Invalid data found when processing input"
    )
    assert str(video_path) in caplog.text
    # Error tracking follows the chain, and the FFmpeg error contains the file path.
    tracked_error = mock_track_exception.call_args.args[0]
    assert str(video_path) not in str(tracked_error)
    assert tracked_error.__cause__ is None
    assert tracked_error.__suppress_context__


def test_get_media_executor_creates_singleton() -> None:
    """Test get_media_executor returns the same executor instance on repeated calls."""
    executor_module._executors.clear()

    executor1 = executor_module.get_media_executor("video_frame")
    executor2 = executor_module.get_media_executor("video_frame")

    assert executor1 is executor2, "Should return the same executor instance"


def test_get_media_executor_has_workers() -> None:
    """Test get_media_executor creates an executor with at least one worker."""
    executor_module._executors.clear()

    executor = executor_module.get_media_executor("video_frame")

    assert executor is not None
    assert executor._max_workers >= 1


def test_stream_frame_multiple_frames_same_video(
    media_test_client: TestClient,
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Test streaming multiple frames from the same video uses caching."""
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    video_path = create_video_file(
        output_path=tmp_path / "test_video.mp4",
        width=320,
        height=240,
        num_frames=5,
        fps=1,
    )

    video_with_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(
            path=str(video_path),
            width=320,
            height=240,
            duration_s=5.0,
            fps=1.0,
        ),
    )
    frame_ids = video_with_frames.frame_sample_ids[:3]

    responses = []
    for frame_id in frame_ids:
        response = media_test_client.get(
            f"/frames/media/{frame_id}",
            params={"quality": "high", "max_width": 80, "max_height": 80},
        )
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        responses.append(response)

    # All should succeed (caching helps with performance)
    assert len(responses) == 3
    assert all(r.status_code == 200 for r in responses)
