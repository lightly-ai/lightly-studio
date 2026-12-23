from __future__ import annotations

import uuid
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_NOT_FOUND, HTTP_STATUS_OK
from lightly_studio.models.collection import SampleType
from lightly_studio.models.video import VideoFrameCreate
from lightly_studio.resolvers import collection_resolver, video_frame_resolver
from tests.helpers_resolvers import create_annotation, create_annotation_label, create_collection
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames


def test_get_all_frames(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    video_frame = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="video1.mp4", duration_s=1, fps=2),
    )

    video_frame_collection_id = video_frame.video_frames_collection_id

    response = test_client.post(
        f"/api/collections/{video_frame_collection_id}/frame/",
        params={
            "offset": 0,
            "limit": 4,
        },
        json={},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    data = result["data"]

    assert result["total_count"] == 2

    assert data[0]["frame_number"] == 0
    assert UUID(data[0]["video"]["sample_id"]) == video_frame.video_sample_id
    assert data[0]["video"]["file_path_abs"] == "video1.mp4"

    assert data[1]["frame_number"] == 1
    assert UUID(data[1]["video"]["sample_id"]) == video_frame.video_sample_id
    assert data[1]["video"]["file_path_abs"] == "video1.mp4"


def test_get_all_frames__without_explicit_pagination(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    # Create a video with 150 frames to test that pagination is removed
    video_frame = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="video1.mp4", duration_s=15, fps=10),
    )

    video_frame_collection_id = video_frame.video_frames_collection_id

    # Test without any pagination parameters - should return all 150 frames
    response = test_client.post(
        f"/api/collections/{video_frame_collection_id}/frame/",
        json={},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    data = result["data"]

    assert result["total_count"] == 150
    assert len(data) == 150

    # Verify first frame
    assert data[0]["frame_number"] == 0
    assert UUID(data[0]["video"]["sample_id"]) == video_frame.video_sample_id
    assert data[0]["video"]["file_path_abs"] == "video1.mp4"

    # Verify last frame
    assert data[149]["frame_number"] == 149
    assert UUID(data[149]["video"]["sample_id"]) == video_frame.video_sample_id
    assert data[149]["video"]["file_path_abs"] == "video1.mp4"


def test_get_all_frames__with_video_id_filter(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    video_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path="video1.mp4", duration_s=1, fps=2),
    )

    create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path="video2.mp4", duration_s=1, fps=2),
    )

    response = test_client.post(
        f"/api/collections/{video_frames.video_frames_collection_id}/frame/",
        params={"offset": 0, "limit": 4},
        json={"filter": {"video_id": str(video_frames.video_sample_id)}},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    data = result["data"]

    assert len(data) == 2

    assert data[0]["frame_number"] == 0
    assert data[0]["video"]["sample_id"] == str(video_frames.video_sample_id)

    assert data[1]["frame_number"] == 1
    assert data[1]["video"]["sample_id"] == str(video_frames.video_sample_id)


def test_get_table_fields_bounds(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    video_frames_collection_id = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/sample1.mp4", fps=5, duration_s=1),
    ).video_frames_collection_id

    response = test_client.get(
        f"/api/collections/{video_frames_collection_id}/frame/bounds",
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert result is not None
    assert result["frame_number"]["min"] == 0
    assert result["frame_number"]["max"] == 4


def test_get_by_id(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    video_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/video1.mp4", duration_s=2.0, fps=1),
    )

    frame_sample_id = video_frames.frame_sample_ids[0]

    response = test_client.get(
        f"/api/collections/{collection_id}/frame/{frame_sample_id}",
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()

    assert UUID(result["sample_id"]) == frame_sample_id
    assert result["video"] is not None
    assert result["video"]["file_path_abs"] == "/path/to/video1.mp4"


def test_get_by_id__unknown_frame(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    response = test_client.get(
        f"/api/collections/{collection.collection_id}/frame/{uuid.uuid4()}",
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


@pytest.mark.parametrize(("rotation_deg", "expected_size"), [(0, (64, 32)), (90, (32, 64))])
def test_get_by_id__display_size(
    test_client: TestClient,
    db_session: Session,
    rotation_deg: int,
    expected_size: tuple[int, int],
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(width=64, height=32),
    )
    frames_collection_id = collection_resolver.get_or_create_child_collection(
        session=db_session,
        collection_id=collection.collection_id,
        sample_type=SampleType.VIDEO_FRAME,
    )
    frame_sample_id = video_frame_resolver.create_many(
        session=db_session,
        collection_id=frames_collection_id,
        samples=[
            VideoFrameCreate(
                frame_number=0,
                frame_timestamp_pts=0,
                frame_timestamp_s=0.0,
                parent_sample_id=video.sample_id,
                rotation_deg=rotation_deg,
            )
        ],
    )[0]

    response = test_client.get(
        f"/api/collections/{frames_collection_id}/frame/{frame_sample_id}",
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert (result["width"], result["height"]) == expected_size
    assert (result["video"]["width"], result["video"]["height"]) == (64, 32)


def test_get_video_frames_count_annotation_views_without_annotations_filter(
    db_session: Session,
    test_client: TestClient,
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    # Create videos
    video_frames_data = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/sample1.mp4"),
    )

    video_frame_collection_id = video_frames_data.video_frames_collection_id
    (video_frame_id, video_frame_id_1) = video_frames_data.frame_sample_ids[0:2]

    # Create annotation classes
    car_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="car",
    )

    airplane_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="airplane",
    )

    create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="house",
    )

    # Create annotations
    create_annotation(
        session=db_session,
        sample_id=video_frame_id,
        annotation_label_id=car_label.annotation_label_id,
        collection_id=video_frame_collection_id,
    )
    create_annotation(
        session=db_session,
        sample_id=video_frame_id_1,
        annotation_label_id=airplane_label.annotation_label_id,
        collection_id=video_frame_collection_id,
    )
    create_annotation(
        session=db_session,
        sample_id=video_frame_id_1,
        annotation_label_id=airplane_label.annotation_label_id,
        collection_id=video_frame_collection_id,
    )

    response = test_client.post(
        f"/api/collections/{video_frame_collection_id}/frame/annotations/count",
        json={
            "filter": {
                "sample_filter": {
                    "annotations_filter": {
                        "annotation_label_ids": [str(airplane_label.annotation_label_id)]
                    }
                }
            }
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    annotations = response.json()

    assert len(annotations) == 2

    assert annotations[0]["label_name"] == "airplane"
    assert annotations[0]["total_count"] == 2
    assert annotations[0]["current_count"] == 2

    assert annotations[1]["label_name"] == "car"
    assert annotations[1]["total_count"] == 1
    assert annotations[1]["current_count"] == 0


def test_get_video_frame_sample_ids(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path="video1.mp4", duration_s=1, fps=2),
    )

    response = test_client.post(
        f"/api/collections/{video_frames.video_frames_collection_id}/frame/sample_ids",
        json={},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert set(response.json()) == {str(sample_id) for sample_id in video_frames.frame_sample_ids}
