from __future__ import annotations

from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlalchemy import event
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_OK,
)
from lightly_studio.api.routes.api.validators import Paginated
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.image import ImageView
from lightly_studio.resolvers import (
    collection_resolver,
    image_resolver,
    tag_resolver,
)
from lightly_studio.resolvers.image_filter import (
    FilterDimensions,
    ImageFilter,
)
from lightly_studio.resolvers.image_resolver.get_all_by_collection_id import (
    GetAllSamplesByCollectionIdResult,
)
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from tests import helpers_workflow
from tests.helpers_resolvers import (
    AnnotationDetails,
    ImageStub,
    create_annotation,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
    create_images,
    create_tag,
)
from tests.resolvers.video.helpers import VideoStub, create_video


def test_read_samples_calls_get_all(mocker: MockerFixture, test_client: TestClient) -> None:
    collection_id = uuid4()

    mocker.patch.object(
        collection_resolver,
        "get_by_id",
        return_value=CollectionTable(collection_id=collection_id, sample_type=SampleType.IMAGE),
    )

    # Mock the sample_resolver
    mock_get_all_by_collection_id = mocker.patch.object(
        image_resolver,
        "get_all_by_collection_id",
        return_value=GetAllSamplesByCollectionIdResult(samples=[], total_count=0),
    )
    # Make the request to the `/images` endpoint
    mock_annotation_label_ids = [uuid4(), uuid4()]
    mock_tag_ids = [uuid4(), uuid4(), uuid4()]
    json_body = {
        "collection_id": str(collection_id),
        "filters": {
            "width": {
                "min": 10,
                "max": 100,
            },
            "height": {
                "min": 10,
                "max": 100,
            },
            "sample_filter": {
                "annotation_label_ids": [str(x) for x in mock_annotation_label_ids],
                "tag_ids": [str(x) for x in mock_tag_ids],
            },
        },
        "text_embedding": [1, 2, 3],
        "pagination": {
            "offset": 0,
            "limit": 100,
        },
    }
    response = test_client.post(f"/api/collections/{collection_id}/images/list", json=json_body)

    # Assert the response
    assert response.status_code == HTTP_STATUS_OK
    assert (
        response.json()["data"] == []
    )  # Empty list as per mocked `get_all_by_collection_id` return value
    assert response.json()["total_count"] == 0

    # Assert that `get_all_by_collection_id` was called with the correct arguments
    mock_get_all_by_collection_id.assert_called_once_with(
        session=mocker.ANY,
        collection_id=collection_id,
        filters=ImageFilter(
            width=FilterDimensions(
                min=10,
                max=100,
            ),
            height=FilterDimensions(
                min=10,
                max=100,
            ),
            sample_filter=SampleFilter(
                annotation_label_ids=mock_annotation_label_ids,
                tag_ids=mock_tag_ids,
            ),
        ),
        pagination=Paginated(offset=0, limit=100),
        text_embedding=json_body["text_embedding"],
        sample_ids=None,
        priority_sample_ids=None,
        order_by=None,
    )


def test_read_images__priority_before_pagination(
    db_session: Session, test_client: TestClient
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path=f"{name}.png") for name in "abcde"],
    )
    a, b, c, d, e = [str(image.sample_id) for image in images]
    ids: list[str] = []
    for offset in (0, 2):
        response = test_client.post(
            f"/api/collections/{collection_id}/images/list",
            json={
                "sample_ids": [a, b, c, d],
                "priority_sample_ids": [e, d, b],
                "pagination": {"offset": offset, "limit": 2},
            },
        )
        assert response.status_code == HTTP_STATUS_OK
        assert response.json()["total_count"] == 4
        ids.extend(image["sample_id"] for image in response.json()["data"])
    assert ids == [b, d, a, c]


def test_read_samples_calls_get_all__no_sample_resolver_mock(
    mocker: MockerFixture,
    test_client: TestClient,
) -> None:
    collection_id = uuid4()

    mocker.patch.object(
        collection_resolver,
        "get_by_id",
        return_value=CollectionTable(collection_id=collection_id, sample_type=SampleType.IMAGE),
    )

    # Make the request to the `/images` endpoint
    mock_annotation_label_ids = [uuid4(), uuid4()]
    mock_tag_ids = [uuid4(), uuid4(), uuid4()]
    json_body = {
        "collection_id": str(collection_id),
        "filters": {
            "width": {
                "min": 10,
                "max": 100,
            },
            "height": {
                "min": 10,
                "max": 100,
            },
            "annotation_label_ids": [str(x) for x in mock_annotation_label_ids],
            "tag_ids": [str(x) for x in mock_tag_ids],
        },
        "text_embedding": [1, 2, 3],
        "pagination": {
            "offset": 0,
            "limit": 100,
        },
    }
    response = test_client.post(f"/api/collections/{collection_id}/images/list", json=json_body)

    # Assert the response
    assert response.status_code == HTTP_STATUS_OK
    assert response.json()["data"] == []  # There are no samples in the database.
    assert response.json()["total_count"] == 0


def test_read_images__query_expr_filter(
    test_client: TestClient,
    db_session: Session,
) -> None:
    """Integration test: QueryExpr with OR across image and annotation fields."""
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    # Three images: one wide, one with a "cat" detection, one with neither.
    wide_image = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/data/wide.png",
        width=800,
    )
    annotated_image = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/data/annotated.png",
        width=200,
    )
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/data/neither.png",
        width=200,
    )

    cat_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="cat",
    )
    create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=annotated_image.sample_id,
        annotation_label_id=cat_label.annotation_label_id,
    )

    # Query: width >= 500 OR has_object_detection(class_name == "cat")
    # Should match wide_image (via width) and annotated_image (via annotation).
    query_expr = {
        "match_expr": {
            "type": "or",
            "children": [
                {
                    "type": "integer_expr",
                    "field": {"table": "image", "name": "width"},
                    "operator": ">=",
                    "value": 500,
                },
                {
                    "type": "object_detection_match_expr",
                    "subexpr": {
                        "type": "string_expr",
                        "field": {
                            "table": "object_detection",
                            "name": "class_name",
                        },
                        "operator": "==",
                        "value": "cat",
                    },
                },
            ],
        },
    }
    json_body = {
        "filters": {
            "sample_filter": {"query_expr": query_expr},
        },
    }
    response = test_client.post(f"/api/collections/{collection_id}/images/list", json=json_body)

    assert response.status_code == HTTP_STATUS_OK
    data = response.json()
    assert data["total_count"] == 2
    returned_ids = {item["sample_id"] for item in data["data"]}
    assert returned_ids == {str(wide_image.sample_id), str(annotated_image.sample_id)}


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        pytest.param({"type": "object_detection_match_expr"}, ["boxes"], id="detections"),
        pytest.param(
            {"type": "classification_match_expr"}, ["classification"], id="classifications"
        ),
        pytest.param({"type": "segmentation_mask_match_expr"}, ["mask"], id="masks"),
        pytest.param(
            {"type": "not", "child": {"type": "object_detection_match_expr"}},
            ["mask", "classification", "raw"],
            id="no-detections",
        ),
    ],
)
def test_read_images__any_annotation_of_type(
    test_client: TestClient, db_session: Session, expression: dict[str, object], expected: list[str]
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    images = {
        name: create_image(
            session=db_session, collection_id=collection_id, file_path_abs=f"/{name}.jpg"
        )
        for name in ["boxes", "mask", "classification", "raw"]
    }
    label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    )
    for name, annotation_type in [
        ("boxes", AnnotationType.OBJECT_DETECTION),
        ("boxes", AnnotationType.OBJECT_DETECTION),
        ("mask", AnnotationType.SEGMENTATION_MASK),
        ("classification", AnnotationType.CLASSIFICATION),
    ]:
        create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=images[name].sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_type=annotation_type,
        )

    response = test_client.post(
        f"/api/collections/{collection_id}/images/list",
        json={"filters": {"sample_filter": {"query_expr": {"match_expr": expression}}}},
    )
    assert response.status_code == HTTP_STATUS_OK
    result = response.json()
    assert result["total_count"] == len(expected)
    assert {row["sample_id"] for row in result["data"]} == {
        str(images[name].sample_id) for name in expected
    }


def test_read_images__query_expr_nonexistent_field(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    query_expr = {
        "match_expr": {
            "type": "string_expr",
            "field": {"table": "invalid", "name": "invalid"},
            "operator": "==",
            "value": "test",
        },
    }
    json_body = {
        "filters": {
            "sample_filter": {"query_expr": query_expr},
        },
    }
    response = test_client.post(f"/api/collections/{collection_id}/images/list", json=json_body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    data = response.json()
    assert data["error"] == "Unknown string field: invalid.invalid"


def test_read_images__query_expr_annotation_field_outside_annotation_query(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    query_expr = {
        "match_expr": {
            "type": "integer_expr",
            "field": {"table": "polygon", "name": "width"},
            "operator": ">",
            "value": 20,
        },
    }
    response = test_client.post(
        f"/api/collections/{collection.collection_id}/images/list",
        json={"filters": {"sample_filter": {"query_expr": query_expr}}},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json()["error"] == "The field polygon.width requires its annotation query."


def test_read_images__query_expr_wrong_context(
    test_client: TestClient,
    db_session: Session,
) -> None:
    """This test documents an edge case behaviour.

    An invalid query referencing a field in the wrong context (e.g. video in an image context) will
    not error out. Instead, SQLAlchemy performs an outer join and samples will be returned if the
    query matches.
    """
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    collection_id = collection.collection_id
    image = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/image.png",
    )

    video_collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    create_video(
        session=db_session,
        collection_id=video_collection.collection_id,
        video=VideoStub(path="/video.mp4"),
    )

    # Video query for image dataset
    query_expr = {
        "match_expr": {
            "type": "string_expr",
            "field": {"table": "video", "name": "file_name"},
            "operator": "==",
            "value": "video.mp4",
        },
    }
    json_body = {
        "filters": {
            "sample_filter": {"query_expr": query_expr},
        },
    }
    response = test_client.post(f"/api/collections/{collection_id}/images/list", json=json_body)

    assert response.status_code == HTTP_STATUS_OK
    data = response.json()
    assert data["total_count"] == 1
    returned_ids = {item["sample_id"] for item in data["data"]}
    assert returned_ids == {str(image.sample_id)}


def test_get_samples_dimensions_calls_get_dimension_bounds(
    mocker: MockerFixture,
    test_client: TestClient,
) -> None:
    collection_id = uuid4()

    mocker.patch.object(
        collection_resolver,
        "get_by_id",
        return_value=CollectionTable(collection_id=collection_id, sample_type=SampleType.IMAGE),
    )

    # Mock sample_resolver.get_dimension_bounds
    mock_get_dimension_bounds = mocker.patch.object(
        image_resolver,
        "get_dimension_bounds",
        return_value={
            "min_width": 0,
            "max_width": 100,
            "min_height": 0,
            "max_height": 100,
        },
    )

    # Make the request to the `/images/dimensions` endpoint
    response = test_client.get(f"/api/collections/{collection_id}/images/dimensions")

    # Assert the response
    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "min_width": 0,
        "max_width": 100,
        "min_height": 0,
        "max_height": 100,
    }

    # Assert that `get_dimension_bounds` was called with the correct arguments
    mock_get_dimension_bounds.assert_called_once_with(
        session=mocker.ANY,
        collection_id=collection_id,
        annotation_label_ids=None,
    )


def test_get_image_histograms(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="/a.png", width=100, height=200),
            ImageStub(path="/b.png", width=300, height=200),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/images/histograms",
        json={
            "filters": {"filter_type": "image", "height": {"min": 0, "max": 10}},
            "bin_count": 2,
            "fields": ["width"],
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    # The height filter excludes both images, which are 200 px high.
    assert response.json() == {"width": {"bin_edges": [100.0, 200.0, 300.0], "counts": [0, 0]}}


def test_get_image_histograms__without_body(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/a.png",
        width=100,
        height=50,
    )

    response = test_client.post(f"/api/collections/{collection_id}/images/histograms")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "width": {"bin_edges": [100.0, 100.0], "counts": [1]},
        "height": {"bin_edges": [50.0, 50.0], "counts": [1]},
    }


def test_get_image_histograms__unknown_field_returns_422(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id

    response = test_client.post(
        f"/api/collections/{collection_id}/images/histograms", json={"fields": ["depth"]}
    )

    assert response.status_code == 422


def test_read_image__batched_annotation_details(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image_id = create_image(session=db_session, collection_id=collection_id).sample_id
    label_id = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    ).annotation_label_id
    annotations = create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(sample_id=image_id, annotation_label_id=label_id, x=10),
            AnnotationDetails(sample_id=image_id, annotation_label_id=label_id, x=12),
        ],
    )
    tag = create_tag(
        session=db_session, collection_id=annotations[0].sample.collection_id, tag_name="review"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[annotations[0].sample_id]
    )
    db_session.expunge_all()
    image = image_resolver.get_by_id(session=db_session, sample_id=image_id)
    assert image is not None
    expected = ImageView.from_image_table(image=image).model_dump(mode="json")
    db_session.expunge_all()

    connection = db_session.connection()
    record_statement = mocker.stub()
    event.listen(connection, "before_cursor_execute", record_statement)
    try:
        response = test_client.get(f"/api/images/{image_id}")
    finally:
        event.remove(connection, "before_cursor_execute", record_statement)

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == expected
    box_detail_queries = sum(
        "FROM object_detection_annotation" in call.args[2]
        for call in record_statement.call_args_list
    )
    assert box_detail_queries == 1


def test_count_image_annotations_by_collection__with_image_filter(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_1 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample1.png",
    )
    image_2 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample2.png",
    )
    image_3 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample3.png",
    )

    dog_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="dog",
    )
    cat_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="cat",
    )

    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_1.sample_id,
                annotation_label_id=cat_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_2.sample_id,
                annotation_label_id=dog_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_3.sample_id,
                annotation_label_id=dog_label.annotation_label_id,
            ),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/images/annotations/count",
        json={
            "filter": {
                "sample_filter": {
                    "annotations_filter": {
                        "annotation_label_ids": [str(dog_label.annotation_label_id)]
                    }
                }
            }
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()

    assert result == [
        {"label_name": "cat", "current_count": 0, "total_count": 1},
        {"label_name": "dog", "current_count": 2, "total_count": 2},
    ]


def test_count_image_annotations_by_collection__without_body(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_1 = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample1.png",
    )
    dog_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="dog",
    )

    create_annotation(
        session=db_session,
        sample_id=image_1.sample_id,
        annotation_label_id=dog_label.annotation_label_id,
        collection_id=collection_id,
    )
    response = test_client.post(
        f"/api/collections/{collection_id}/images/annotations/count",
    )

    assert response.status_code == HTTP_STATUS_OK
    result = response.json()

    assert result == [
        {"label_name": "dog", "current_count": 1, "total_count": 1},
    ]


def test_count_image_annotations_by_collection__count_mode_samples(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/image_a.png",
    )
    image_b = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/image_b.png",
    )

    car_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="car",
    )
    person_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="person",
    )

    # image_a: car, car, person — image_b: car
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=car_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=car_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=person_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_b.sample_id,
                annotation_label_id=car_label.annotation_label_id,
            ),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/images/annotations/count",
        json={"count_mode": "samples"},
    )

    assert response.status_code == HTTP_STATUS_OK
    result = {row["label_name"]: row["total_count"] for row in response.json()}
    assert result["car"] == 2
    assert result["person"] == 1


def test_count_image_annotations_by_collection__count_mode_samples_with_filter(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    image_a = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/image_a.png",
    )
    image_b = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/image_b.png",
    )

    car_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="car",
    )
    person_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="person",
    )

    # image_a: car, car, person — image_b: car
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=car_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=car_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=person_label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=image_b.sample_id,
                annotation_label_id=car_label.annotation_label_id,
            ),
        ],
    )

    # Filter to images with a person annotation (only image_a) + samples count mode.
    response = test_client.post(
        f"/api/collections/{collection_id}/images/annotations/count",
        json={
            "count_mode": "samples",
            "filter": {
                "sample_filter": {
                    "annotations_filter": {
                        "annotation_label_ids": [str(person_label.annotation_label_id)]
                    }
                }
            },
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    result = {
        row["label_name"]: (row["current_count"], row["total_count"]) for row in response.json()
    }
    # current: only image_a passes the filter — 1 distinct sample for car, 1 for person
    assert result["car"] == (1, 2)
    assert result["person"] == (1, 1)


def test_count_image_annotations_by_collection__sources_only_filter(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    image_a = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/path/to/image_a.png"
    )
    image_b = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/path/to/image_b.png"
    )
    car_label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="car"
    )
    person_label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="person"
    )
    source_a = create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_a.sample_id, annotation_label_id=car_label.annotation_label_id
            ),
            AnnotationDetails(
                sample_id=image_b.sample_id, annotation_label_id=car_label.annotation_label_id
            ),
        ],
        collection_name="source_a",
    )
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_b.sample_id, annotation_label_id=person_label.annotation_label_id
            ),
        ],
        collection_name="source_b",
    )

    # The frontend sends unused annotation filter fields as explicit nulls.
    response = test_client.post(
        f"/api/collections/{collection_id}/images/annotations/count",
        json={
            "filter": {
                "sample_filter": {
                    "annotations_filter": {
                        "collection_ids": [str(source_a[0].annotation_collection_id)],
                        "annotation_label_ids": None,
                    }
                }
            },
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [{"label_name": "car", "current_count": 2, "total_count": 2}]


def test_count_image_annotations_by_collection__count_mode_invalid(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id

    response = test_client.post(
        f"/api/collections/{collection_id}/images/annotations/count",
        json={"count_mode": "invalid"},
    )

    assert response.status_code == 422


def test_count_unannotated_images(test_client: TestClient, db_session: Session) -> None:
    collection = create_collection(session=db_session)
    images = create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="unannotated_1.png"), ImageStub(path="unannotated_2.png")],
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/images/unannotated/count",
        json={"filter": {"sample_filter": {"sample_ids": [str(images[0].sample_id)]}}},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"current_count": 1, "total_count": 2}


def test_get_image_sample_ids(
    test_client: TestClient,
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs="/path/to/sample.png",
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/images/sample_ids",
        json={},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == [str(image.sample_id)]


@pytest.fixture
def workflow_tables(db_session: Session) -> Generator[None, None, None]:
    with helpers_workflow.workflow_tables(session=db_session):
        yield


@pytest.mark.usefixtures("workflow_tables")
def test_read_images__workflow(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    batched = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/data/a.png"
    )
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/data/b.png")
    project_id = helpers_workflow.create_project(session=db_session, dataset_id=collection_id)
    helpers_workflow.add_batch_files(
        session=db_session, project_id=project_id, states={batched.sample_id: "rework"}
    )

    response = test_client.post(f"/api/collections/{collection_id}/images/list", json={})

    assert response.status_code == HTTP_STATUS_OK
    data = response.json()["data"]
    assert data[0]["workflow"]["project_id"] == str(project_id)
    assert data[0]["workflow"]["batch_id"]
    assert data[0]["workflow"]["state"] == "rework"
    assert data[1]["workflow"] is None
