from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_OK
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationView
from lightly_studio.models.annotation.object_detection import ObjectDetectionAnnotationView
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.annotation.polygon import PolygonAnnotationView
from lightly_studio.models.annotation.segmentation import (
    SegmentationAnnotationView,
)
from lightly_studio.models.annotation_label import AnnotationLabelTable
from lightly_studio.models.attribute import AttributeOptionTable, AttributeTable
from lightly_studio.models.collection import CollectionTable
from lightly_studio.models.image import ImageTable
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service.create_annotation import AnnotationCreateParams
from tests.helpers_resolvers import create_collection


def test_create_annotation_object_detection(
    mocker: MockerFixture,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    expected_label = annotation_labels[0]
    parent_sample_id = samples[0].sample_id

    spy_create_annotation = mocker.spy(annotations_service, "create_annotation")
    route = f"/api/collections/{collection.collection_id!s}/annotations"

    response = test_client.post(
        route,
        json={
            "annotation_label_id": str(expected_label.annotation_label_id),
            "annotation_type": AnnotationType.OBJECT_DETECTION,
            "collection_id": str(collection.collection_id),
            "parent_sample_id": str(parent_sample_id),
            "x": 10,
            "y": 20,
            "width": 30,
            "height": 40,
        },
    )

    spy_create_annotation.assert_called_once_with(
        session=mocker.ANY,
        annotation=AnnotationCreateParams.model_validate(
            {
                "annotation_label_id": str(expected_label.annotation_label_id),
                "annotation_type": AnnotationType.OBJECT_DETECTION,
                "collection_id": str(collection.collection_id),
                "parent_sample_id": str(parent_sample_id),
                "x": 10,
                "y": 20,
                "width": 30,
                "height": 40,
            }
        ),
    )

    assert response.status_code == HTTP_STATUS_OK
    result = AnnotationView(**response.json())

    assert result == AnnotationView(
        annotation_type=AnnotationType.OBJECT_DETECTION,
        sample_id=result.sample_id,
        annotation_collection_id=result.annotation_collection_id,
        parent_sample_id=UUID(str(parent_sample_id)),
        annotation_label=AnnotationView.AnnotationLabel.model_validate(expected_label),
        created_at=result.created_at,
        object_detection_details=ObjectDetectionAnnotationView(
            x=10,
            y=20,
            width=30,
            height=40,
        ),
        tags=[],
    )


def test_create_annotation_segmentation_mask(
    mocker: MockerFixture,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    expected_label = annotation_labels[0]
    parent_sample_id = samples[0].sample_id

    spy_create_annotation = mocker.spy(annotations_service, "create_annotation")
    route = f"/api/collections/{collection.collection_id!s}/annotations"

    response = test_client.post(
        route,
        json={
            "annotation_label_id": str(expected_label.annotation_label_id),
            "annotation_type": AnnotationType.SEGMENTATION_MASK,
            "collection_id": str(collection.collection_id),
            "parent_sample_id": str(parent_sample_id),
            "x": 10,
            "y": 20,
            "width": 30,
            "height": 40,
            "segmentation_mask": [0, 1, 1, 0, 0, 1],
        },
    )

    spy_create_annotation.assert_called_once_with(
        session=mocker.ANY,
        annotation=AnnotationCreateParams.model_validate(
            {
                "annotation_label_id": str(expected_label.annotation_label_id),
                "annotation_type": AnnotationType.SEGMENTATION_MASK,
                "collection_id": str(collection.collection_id),
                "parent_sample_id": str(parent_sample_id),
                "x": 10,
                "y": 20,
                "width": 30,
                "height": 40,
                "segmentation_mask": [0, 1, 1, 0, 0, 1],
            }
        ),
    )

    assert response.status_code == HTTP_STATUS_OK
    result = AnnotationView(**response.json())

    assert result == AnnotationView(
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        sample_id=result.sample_id,
        annotation_collection_id=result.annotation_collection_id,
        parent_sample_id=UUID(str(parent_sample_id)),
        annotation_label=AnnotationView.AnnotationLabel.model_validate(expected_label),
        created_at=result.created_at,
        segmentation_details=SegmentationAnnotationView(
            x=10,
            y=20,
            width=30,
            height=40,
            segmentation_mask=[0, 1, 1, 0, 0, 1],
        ),
        tags=[],
    )


def test_create_annotation__polygon(
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    route = f"/api/collections/{collection.collection_id!s}/annotations"

    response = test_client.post(
        route,
        json={
            "annotation_label_id": str(annotation_labels[0].annotation_label_id),
            "annotation_type": "polygon",
            "parent_sample_id": str(samples[0].sample_id),
            "polygons": [[[0, 0], [2, 0], [2, 2]]],
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    result = AnnotationView(**response.json())
    assert result.annotation_type == AnnotationType.POLYGON
    assert result.polygon_details == PolygonAnnotationView(
        x=0,
        y=0,
        width=2,
        height=2,
        polygons=[[(0.0, 0.0), (2.0, 0.0), (2.0, 2.0)]],
    )


def test_create_annotation__polygon_too_few_vertices(
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    route = f"/api/collections/{collection.collection_id!s}/annotations"

    response = test_client.post(
        route,
        json={
            "annotation_label_id": str(annotation_labels[0].annotation_label_id),
            "annotation_type": "polygon",
            "parent_sample_id": str(samples[0].sample_id),
            "polygons": [[[0, 0], [2, 0]]],
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "at least 3 vertices" in response.json()["error"]


def test_create_annotation_classification(
    mocker: MockerFixture,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    expected_label = annotation_labels[0]
    parent_sample_id = samples[0].sample_id

    spy_create_annotation = mocker.spy(annotations_service, "create_annotation")
    route = f"/api/collections/{collection.collection_id!s}/annotations"

    response = test_client.post(
        route,
        json={
            "annotation_label_id": str(expected_label.annotation_label_id),
            "annotation_type": AnnotationType.CLASSIFICATION,
            "collection_id": str(collection.collection_id),
            "parent_sample_id": str(parent_sample_id),
        },
    )

    spy_create_annotation.assert_called_once_with(
        session=mocker.ANY,
        annotation=AnnotationCreateParams.model_validate(
            {
                "annotation_label_id": str(expected_label.annotation_label_id),
                "annotation_type": AnnotationType.CLASSIFICATION,
                "collection_id": str(collection.collection_id),
                "parent_sample_id": str(parent_sample_id),
            }
        ),
    )

    assert response.status_code == HTTP_STATUS_OK
    result = AnnotationView(**response.json())

    assert result == AnnotationView(
        annotation_type=AnnotationType.CLASSIFICATION,
        sample_id=result.sample_id,
        annotation_collection_id=result.annotation_collection_id,
        parent_sample_id=UUID(str(parent_sample_id)),
        annotation_label=AnnotationView.AnnotationLabel.model_validate(expected_label),
        created_at=result.created_at,
        tags=[],
    )


def test_create_annotation_with_collection_name(
    mocker: MockerFixture,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    expected_label = annotation_labels[0]
    parent_sample_id = samples[0].sample_id
    collection_name = "test-collection"

    spy_create_annotation = mocker.spy(annotations_service, "create_annotation")
    route = f"/api/collections/{collection.collection_id!s}/annotations"

    response = test_client.post(
        route,
        json={
            "annotation_label_id": str(expected_label.annotation_label_id),
            "annotation_type": AnnotationType.CLASSIFICATION,
            "annotation_collection_name": collection_name,
            "collection_id": str(collection.collection_id),
            "parent_sample_id": str(parent_sample_id),
        },
    )

    spy_create_annotation.assert_called_once_with(
        session=mocker.ANY,
        annotation=AnnotationCreateParams.model_validate(
            {
                "annotation_label_id": str(expected_label.annotation_label_id),
                "annotation_type": AnnotationType.CLASSIFICATION,
                "annotation_collection_name": collection_name,
                "collection_id": str(collection.collection_id),
                "parent_sample_id": str(parent_sample_id),
            }
        ),
    )

    assert response.status_code == HTTP_STATUS_OK
    result = AnnotationView(**response.json())

    assert result == AnnotationView(
        annotation_type=AnnotationType.CLASSIFICATION,
        sample_id=result.sample_id,
        annotation_collection_id=result.annotation_collection_id,
        parent_sample_id=UUID(str(parent_sample_id)),
        annotation_label=AnnotationView.AnnotationLabel.model_validate(expected_label),
        created_at=result.created_at,
        tags=[],
    )


def test_create_annotation_cuboid_3d(
    mocker: MockerFixture,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    expected_label = annotation_labels[0]
    parent_sample_id = samples[0].sample_id

    spy_create_annotation = mocker.spy(annotations_service, "create_annotation")
    route = f"/api/collections/{collection.collection_id!s}/annotations"

    response = test_client.post(
        route,
        json={
            "annotation_label_id": str(expected_label.annotation_label_id),
            "annotation_type": AnnotationType.CUBOID_3D,
            "collection_id": str(collection.collection_id),
            "parent_sample_id": str(parent_sample_id),
            "cuboid_3d": {
                "frame_id": "odom",
                "px": 1.0,
                "py": 0.0,
                "pz": 0.5,
                "qx": 0.0,
                "qy": 0.0,
                "qz": 0.0,
                "qw": 1.0,
                "sx": 2.0,
                "sy": 1.0,
                "sz": 1.5,
            },
        },
    )

    spy_create_annotation.assert_called_once_with(
        session=mocker.ANY,
        annotation=AnnotationCreateParams.model_validate(
            {
                "annotation_label_id": str(expected_label.annotation_label_id),
                "annotation_type": AnnotationType.CUBOID_3D,
                "collection_id": str(collection.collection_id),
                "parent_sample_id": str(parent_sample_id),
                "cuboid_3d": {
                    "frame_id": "odom",
                    "px": 1.0,
                    "py": 0.0,
                    "pz": 0.5,
                    "qx": 0.0,
                    "qy": 0.0,
                    "qz": 0.0,
                    "qw": 1.0,
                    "sx": 2.0,
                    "sy": 1.0,
                    "sz": 1.5,
                },
            }
        ),
    )

    assert response.status_code == HTTP_STATUS_OK
    result = AnnotationView(**response.json())

    assert result == AnnotationView(
        annotation_type=AnnotationType.CUBOID_3D,
        sample_id=result.sample_id,
        annotation_collection_id=result.annotation_collection_id,
        parent_sample_id=UUID(str(parent_sample_id)),
        annotation_label=AnnotationView.AnnotationLabel.model_validate(expected_label),
        created_at=result.created_at,
        cuboid_3d_details=Cuboid3DAnnotationView(
            frame_id="odom",
            px=1.0,
            py=0.0,
            pz=0.5,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=2.0,
            sy=1.0,
            sz=1.5,
            interpolated=False,
        ),
        tags=[],
    )


def test_create_annotation_cuboid_3d__with_object_track(
    db_session: Session,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    (track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id!s}/annotations",
        json={
            "annotation_label_id": str(annotation_labels[0].annotation_label_id),
            "annotation_type": AnnotationType.CUBOID_3D,
            "parent_sample_id": str(samples[0].sample_id),
            "object_track_id": str(track_id),
            "cuboid_3d": {
                "frame_id": "odom",
                "px": 1.0,
                "py": 0.0,
                "pz": 0.5,
                "qx": 0.0,
                "qy": 0.0,
                "qz": 0.0,
                "qw": 1.0,
                "sx": 2.0,
                "sy": 1.0,
                "sz": 1.5,
                "interpolated": True,
            },
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    result = AnnotationView(**response.json())
    assert result.object_track_id == track_id
    assert result.cuboid_3d_details is not None
    assert result.cuboid_3d_details.interpolated is True


def test_create_annotation__attribute_values(
    db_session: Session,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    visibility = AttributeTable(dataset_id=collection.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add(good)
    db_session.commit()

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/annotations",
        json={
            "annotation_label_id": str(annotation_labels[0].annotation_label_id),
            "annotation_type": "object_detection",
            "parent_sample_id": str(samples[0].sample_id),
            "x": 10,
            "y": 20,
            "width": 30,
            "height": 40,
            "attribute_values": [
                {
                    "attribute_id": str(visibility.attribute_id),
                    "attribute_option_id": str(good.attribute_option_id),
                }
            ],
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    annotation = test_client.get(
        f"/api/collections/{collection.collection_id}/annotations/{response.json()['sample_id']}"
    )
    assert annotation.json()["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(visibility.attribute_id), "name": "visibility"},
            "option": {"attribute_option_id": str(good.attribute_option_id), "name": "good"},
            "source": "set",
        }
    ]


def test_create_annotation__attribute_of_other_dataset(
    db_session: Session,
    collection: CollectionTable,
    test_client: TestClient,
    samples: list[ImageTable],
    annotation_labels: list[AnnotationLabelTable],
) -> None:
    other_dataset = create_collection(session=db_session, collection_name="other")
    parked = AttributeTable(dataset_id=other_dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/annotations",
        json={
            "annotation_label_id": str(annotation_labels[0].annotation_label_id),
            "annotation_type": "object_detection",
            "parent_sample_id": str(samples[0].sample_id),
            "x": 10,
            "y": 20,
            "width": 30,
            "height": 40,
            "attribute_values": [
                {
                    "attribute_id": str(parked.attribute_id),
                    "attribute_option_id": str(yes.attribute_option_id),
                }
            ],
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    # The rejected request leaves no annotation behind.
    assert annotation_resolver.get_all(session=db_session).annotations == []
