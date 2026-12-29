from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import metadata_resolver, video_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
)
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames, create_videos


def test_get_all_videos(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    create_videos(
        session=db_session,
        collection_id=collection_id,
        videos=[
            VideoStub(path="/path/to/sample1.mp4"),
            VideoStub(path="/path/to/sample2.mp4"),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/video/",
        params={
            "offset": 0,
            "limit": 2,
        },
        json={},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()

    data = result["data"]

    assert result["total_count"] == 2
    assert data[0]["file_path_abs"].endswith("sample1.mp4")
    assert data[1]["file_path_abs"].endswith("sample2.mp4")


@pytest.mark.parametrize(
    ("query_spec", "expected_names"),
    [
        (("duration_s", "ordinal_float_expr", ">", 10), ["long.mp4"]),
        (("duration_s", "ordinal_float_expr", ">=", 10), ["boundary.mp4", "long.mp4"]),
        (("duration_s", "ordinal_float_expr", "<", 10), ["short.mp4"]),
        (("duration_s", "ordinal_float_expr", "<=", 10), ["boundary.mp4", "short.mp4"]),
        (("duration_s", "ordinal_float_expr", "==", 10), ["boundary.mp4"]),
        (("duration_s", "ordinal_float_expr", "!=", 10), ["long.mp4", "short.mp4"]),
        (("fps", "equality_float_expr", "==", 30), ["boundary.mp4", "unknown.mp4"]),
        (("fps", "equality_float_expr", "!=", 30), ["long.mp4", "short.mp4"]),
    ],
)
def test_get_all_videos__numeric_query(
    test_client: TestClient,
    db_session: Session,
    query_spec: tuple[str, str, str, int],
    expected_names: list[str],
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    create_videos(
        session=db_session,
        collection_id=collection.collection_id,
        videos=[
            VideoStub(path="/videos/unknown.mp4", duration_s=None, fps=30),
            VideoStub(path="/videos/short.mp4", duration_s=5, fps=20),
            VideoStub(path="/videos/boundary.mp4", duration_s=10, fps=30),
            VideoStub(path="/videos/long.mp4", duration_s=12.5, fps=60),
        ],
    )
    field, expression_type, operator, value = query_spec
    expression = {
        "type": expression_type,
        "field": {"table": "video", "name": field},
        "operator": operator,
        "value": value,
    }
    response = test_client.post(
        f"/api/collections/{collection.collection_id}/video/",
        json={"filter": {"sample_filter": {"query_expr": {"match_expr": expression}}}},
    )
    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert result["total_count"] == len(expected_names)
    assert sorted(video["file_name"] for video in result["data"]) == expected_names


def test_get_all_videos__with_sort_by_video_field(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    create_videos(
        session=db_session,
        collection_id=collection_id,
        videos=[
            VideoStub(path="/path/to/sample1.mp4", fps=10.0),
            VideoStub(path="/path/to/sample2.mp4", fps=30.0),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/video/",
        params={"offset": 0, "limit": 2},
        json={"sort_by": [{"source": "video", "field_name": "fps", "direction": "desc"}]},
    )

    assert response.status_code == HTTP_STATUS_OK
    data = response.json()["data"]

    assert [sample["file_name"] for sample in data] == ["sample2.mp4", "sample1.mp4"]
    assert [sample["order_value"] for sample in data] == [30.0, 10.0]


def test_get_all_videos__with_sort_by_metadata(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    sample_ids = create_videos(
        session=db_session,
        collection_id=collection_id,
        videos=[
            VideoStub(path="/path/to/sample1.mp4"),
            VideoStub(path="/path/to/sample2.mp4"),
        ],
    )
    for sample_id, blur_score in zip(sample_ids, [0.8, 0.2]):
        metadata_resolver.set_value_for_sample(
            session=db_session,
            sample_id=sample_id,
            key="blur_score",
            value=blur_score,
        )

    response = test_client.post(
        f"/api/collections/{collection_id}/video/",
        params={"offset": 0, "limit": 2},
        json={"sort_by": [{"source": "metadata", "field_name": "blur_score", "direction": "asc"}]},
    )

    assert response.status_code == HTTP_STATUS_OK
    data = response.json()["data"]

    assert [sample["file_name"] for sample in data] == ["sample2.mp4", "sample1.mp4"]
    assert [sample["order_value"] for sample in data] == [0.2, 0.8]


def test_get_all_videos__rejects_unknown_sort_field(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/video/",
        params={"offset": 0, "limit": 2},
        json={"sort_by": [{"source": "video", "field_name": "nope", "direction": "asc"}]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_get_all_videos__rejects_image_sort_source(
    test_client: TestClient, db_session: Session
) -> None:
    # An image field is not reachable from a video query, so SQLAlchemy would add
    # `ImageTable` as an unrelated FROM and cross-join every image with every video.
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/video/",
        params={"offset": 0, "limit": 2},
        json={"sort_by": [{"source": "image", "field_name": "width", "direction": "asc"}]},
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_get_all_videos__rejects_evaluation_metric_sort_source(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/video/",
        params={"offset": 0, "limit": 2},
        json={
            "sort_by": [
                {
                    "source": "evaluation_metric",
                    "evaluation_run_name": "run",
                    "metric_name": "iou",
                    "direction": "asc",
                }
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_get_all_videos__with_width_filter(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    create_videos(
        session=db_session,
        collection_id=collection_id,
        videos=[
            VideoStub(path="/path/to/sample1.mp4", width=800, height=1000),
            VideoStub(path="/path/to/sample2.mp4"),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/video/",
        params={
            "offset": 0,
            "limit": 2,
        },
        json={"filter": {"width": {"min": 800, "height": 1000}}},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()

    data = result["data"]

    assert result["total_count"] == 1
    assert data[0]["file_path_abs"].endswith("sample1.mp4")


def test_get_video_sample_ids(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    video_ids = create_videos(
        session=db_session,
        collection_id=collection_id,
        videos=[
            VideoStub(path="/path/to/sample1.mp4", width=800, height=1000),
            VideoStub(path="/path/to/sample2.mp4", width=400, height=600),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/video/sample_ids",
        json={"filter": {"width": {"min": 700}}},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()

    assert len(result) == 1
    assert UUID(result[0]) == video_ids[0]


def test_get_video_sample_ids__query_expr_filter(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id
    video_ids = create_videos(
        session=db_session,
        collection_id=collection_id,
        videos=[
            VideoStub(path="/path/to/sample0.mp4", width=800, height=1000),
            VideoStub(path="/path/to/sample1.mp4", width=400, height=600),
        ],
    )

    query_expr = {
        "match_expr": {
            "type": "string_expr",
            "field": {"table": "video", "name": "file_name"},
            "operator": "==",
            "value": "sample1.mp4",
        },
    }
    json_body = {
        "filter": {
            "sample_filter": {"query_expr": query_expr},
        },
    }
    response = test_client.post(
        f"/api/collections/{collection_id}/video/sample_ids",
        json=json_body,
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert len(result) == 1
    assert UUID(result[0]) == video_ids[1]


def test_get_video_by_id(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    create_videos(
        session=db_session,
        collection_id=collection_id,
        videos=[
            VideoStub(path="/path/to/sample1.mp4"),
            VideoStub(path="/path/to/sample2.mp4"),
        ],
    )
    videos = video_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=collection_id,
    ).samples

    sample_id = videos[0].sample_id

    response = test_client.get(
        f"/api/videos/{sample_id}",
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert UUID(result["sample_id"]) == sample_id
    assert result["file_path_abs"].endswith("sample1.mp4")


def test_get_video_by_id__attribute_values(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    [video_id] = create_videos(
        session=db_session,
        collection_id=collection.collection_id,
        videos=[VideoStub(path="/path/to/sample1.mp4")],
    )
    label = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="highway"
    )
    [classification] = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
            )
        ],
    )
    visibility = AttributeTable(dataset_id=collection.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add(good)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=classification.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    response = test_client.get(f"/api/videos/{video_id}")

    assert response.status_code == HTTP_STATUS_OK
    [annotation] = response.json()["sample"]["annotations"]
    assert annotation["sample_id"] == str(classification.sample_id)
    assert annotation["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(visibility.attribute_id), "name": "visibility"},
            "option": {"attribute_option_id": str(good.attribute_option_id), "name": "good"},
            "source": "set",
        }
    ]


def test_get_video_by_id__not_found(test_client: TestClient) -> None:
    response = test_client.get(f"/api/videos/{UUID(int=1)}")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_get_fields_bounds(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    video_frame_id_1 = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/sample1.mp4", fps=5, duration_s=5, width=200, height=250),
    ).frame_sample_ids[0]
    video_frame_id_2 = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/sample2.mp4", fps=2, duration_s=8, width=300, height=450),
    ).frame_sample_ids[0]
    video_frame_id_3 = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/sample3.mp4", fps=30, duration_s=10, width=500, height=550),
    ).frame_sample_ids[0]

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

    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video_frame_id_1,
                annotation_label_id=car_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=video_frame_id_2,
                annotation_label_id=car_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=video_frame_id_3,
                annotation_label_id=airplane_label.annotation_label_id,
            ),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/video/bounds",
        json={"annotations_frames_labels_id": [str(car_label.annotation_label_id)]},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert result is not None
    assert result["fps"]["min"] == 2
    assert result["fps"]["max"] == 5
    assert result["duration_s"]["min"] == 5
    assert result["duration_s"]["max"] == 8
    assert result["width"]["min"] == 200
    assert result["width"]["max"] == 300
    assert result["height"]["min"] == 250
    assert result["height"]["max"] == 450


def test_count_video_frame_annotations_by_video_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    # Create videos
    video_frames_data = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/sample1.mp4"),
    )

    video_frames_data_1 = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/sample2.mp4"),
    )

    video_frame_id = video_frames_data.frame_sample_ids[0]
    video_frame_id_1 = video_frames_data_1.frame_sample_ids[0]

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

    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video_frame_id,
                annotation_label_id=car_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=video_frame_id_1,
                annotation_label_id=airplane_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=video_frame_id_1,
                annotation_label_id=airplane_label.annotation_label_id,
            ),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/video/annotations/count",
        params={
            "offset": 0,
            "limit": 2,
        },
        json={
            "filter": {
                "frame_annotation_filter": {
                    "annotation_label_ids": [str(airplane_label.annotation_label_id)]
                }
            }
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()

    assert len(result) == 2
    assert result[0]["label_name"] == "airplane"
    assert result[0]["total_count"] == 1
    assert result[0]["current_count"] == 1

    assert result[1]["label_name"] == "car"
    assert result[1]["total_count"] == 1
    assert result[1]["current_count"] == 0


def test_count_unannotated_videos(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    videos = create_videos(
        session=db_session,
        collection_id=collection.collection_id,
        videos=[VideoStub(path="unannotated_1.mp4"), VideoStub(path="unannotated_2.mp4")],
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/video/unannotated/count",
        json={"filter": {"sample_filter": {"sample_ids": [str(videos[0])]}}},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"current_count": 1, "total_count": 2}
