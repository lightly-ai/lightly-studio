from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import sample_write_check
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sequence import SampleSequenceLinkCreate
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_resolver,
    attribute_resolver,
    collection_resolver,
    object_track_resolver,
    sequence_resolver,
)
from tests.api.sample_write_check.helpers import DenyAllSamples
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_helpers
from tests.resolvers.sequence_resolver import helpers as sequence_helpers

MISSING_ID = UUID("00000000-0000-0000-0000-000000000001")


def test_v1_batch_get_annotations(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    unannotated = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png"
    )
    label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    )
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    ).sample_id

    response = test_client.post(
        "/api/v1/annotations:batchGet",
        json={"parent_sample_ids": [str(image.sample_id), str(unannotated.sample_id)]},
    )

    assert response.status_code == HTTP_STATUS_OK
    annotations = response.json()["annotations"]
    assert [annotation["sample_id"] for annotation in annotations] == [str(annotation_id)]
    assert annotations[0]["annotation_label"]["annotation_label_name"] == "cat"


def test_v1_batch_get_annotations__object_track(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    (parent_track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=7, dataset_id=collection.dataset_id)],
    )
    (child_track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=8,
                dataset_id=collection.dataset_id,
                parent_object_track_id=parent_track_id,
            )
        ],
    )
    truck = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="truck"
    )
    cabin = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="cabin"
    )
    annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection.collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=image.sample_id,
                annotation_label_id=label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                object_track_id=track_id,
                x=1,
                y=2,
                width=3,
                height=4,
            )
            for label_id, track_id in [
                (truck.annotation_label_id, parent_track_id),
                (cabin.annotation_label_id, child_track_id),
            ]
        ],
    )

    response = test_client.post(
        "/api/v1/annotations:batchGet", json={"parent_sample_ids": [str(image.sample_id)]}
    )

    assert response.status_code == HTTP_STATUS_OK
    annotations = {
        annotation["annotation_label"]["annotation_label_name"]: annotation
        for annotation in response.json()["annotations"]
    }
    cabin_annotation = annotations["cabin"]
    assert cabin_annotation["object_detection_details"] == {"x": 1, "y": 2, "width": 3, "height": 4}
    assert cabin_annotation["object_track_number"] == 8
    assert cabin_annotation["parent_object_track_number"] == 7
    assert cabin_annotation["parent_object_track_class_name"] == "truck"
    assert annotations["truck"]["parent_object_track_class_name"] is None


def test_v1_batch_get_annotations__annotation_source(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    ground_truth, prediction = [
        create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_collection_name=name,
        )
        for name in ["ground_truth", "predictions"]
    ]
    assert ground_truth.annotation_collection_id != prediction.annotation_collection_id

    response = test_client.post(
        "/api/v1/annotations:batchGet",
        json={
            "parent_sample_ids": [str(image.sample_id)],
            "annotation_source_id": str(prediction.annotation_collection_id),
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    annotations = response.json()["annotations"]
    assert [annotation["sample_id"] for annotation in annotations] == [str(prediction.sample_id)]


def test_v1_batch_get_annotations__no_samples(test_client: TestClient) -> None:
    response = test_client.post("/api/v1/annotations:batchGet", json={"parent_sample_ids": []})

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"annotations": []}


def test_v1_batch_get_annotations__too_many_samples(test_client: TestClient) -> None:
    sample_ids = [str(UUID(int=i)) for i in range(MAX_SAMPLE_IDS_PER_REQUEST + 1)]

    response = test_client.post(
        "/api/v1/annotations:batchGet", json={"parent_sample_ids": sample_ids}
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_create_annotations(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    covered = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "object_detection",
        "parent_sample_id": str(image.sample_id),
        "x": 1,
        "y": 2,
        "width": 3,
        "height": 4,
    }
    body = {
        "annotations": [annotation],
        "collection_name": "predictions",
        "covered_sample_ids": [str(covered.sample_id)],
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create", json=body
    )

    assert response.status_code == HTTP_STATUS_CREATED
    (annotation_id,) = response.json()["annotation_ids"]
    (created,) = annotation_resolver.get_by_ids(
        session=db_session, annotation_ids=[UUID(annotation_id)]
    )
    assert created.parent_sample_id == image.sample_id
    assert created.object_detection_details is not None
    assert created.object_detection_details.width == 3
    predictions_id = collection_resolver.get_by_name(
        session=db_session, name="predictions", parent_collection_id=collection_id
    )
    assert created.annotation_collection_id == predictions_id
    assert predictions_id is not None
    covered_sample_ids = annotation_collection_coverage_resolver.list_by_collection_id(
        session=db_session, annotation_collection_id=predictions_id
    )
    assert set(covered_sample_ids) == {image.sample_id, covered.sample_id}


def test_v1_create_annotations__ns_span_as_strings(
    test_client: TestClient, db_session: Session
) -> None:
    # A JSON number above 2**53 loses precision in a JavaScript client, so the client sends a
    # string.
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(fixture.sample_id),
        "start_time_ns": "1700000000000000001",
        "end_time_ns": "1700000000500000000",
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create",
        json={"annotations": [annotation]},
    )

    assert response.status_code == HTTP_STATUS_CREATED
    (annotation_id,) = response.json()["annotation_ids"]
    (created,) = annotation_resolver.get_by_ids(
        session=db_session, annotation_ids=[UUID(annotation_id)]
    )
    assert created.temporal_span_details is not None
    assert created.temporal_span_details.start_time_ns == 1_700_000_000_000_000_001
    assert created.temporal_span_details.end_time_ns == 1_700_000_000_500_000_000


def test_v1_create_annotations__attribute_values(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    parked = AttributeTable(dataset_id=collection.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    no = AttributeOptionTable(attribute_id=parked.attribute_id, name="no", position=1)
    db_session.add_all([yes, no])
    db_session.commit()
    get_attributes = mocker.spy(attribute_resolver, "get_all_by_dataset_id")

    response = test_client.post(
        f"/api/v1/collections/{collection.collection_id}/annotations:create",
        json={
            "annotations": [
                {
                    "parent_sample_id": str(image.sample_id),
                    "annotation_label_id": str(label.annotation_label_id),
                    "annotation_type": "classification",
                    "attribute_values": [
                        {
                            "attribute_id": str(parked.attribute_id),
                            "attribute_option_id": str(yes.attribute_option_id),
                        }
                    ],
                },
                {
                    "parent_sample_id": str(image.sample_id),
                    "annotation_label_id": str(label.annotation_label_id),
                    "annotation_type": "classification",
                    "attribute_values": [
                        {
                            "attribute_id": str(parked.attribute_id),
                            "attribute_option_id": str(no.attribute_option_id),
                        }
                    ],
                },
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_CREATED
    first_id, second_id = response.json()["annotation_ids"]
    assert {
        (str(value.sample_id), value.attribute_option_id)
        for value in db_session.exec(select(AttributeValueTable)).all()
    } == {(first_id, yes.attribute_option_id), (second_id, no.attribute_option_id)}
    # The attributes are read once for the request, not once for each annotation.
    get_attributes.assert_called_once()


def test_v1_create_annotations__no_attribute_values(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    get_attributes = mocker.spy(attribute_resolver, "get_all_by_dataset_id")

    response = test_client.post(
        f"/api/v1/collections/{collection.collection_id}/annotations:create",
        json={
            "annotations": [
                {
                    "parent_sample_id": str(image.sample_id),
                    "annotation_label_id": str(label.annotation_label_id),
                    "annotation_type": "classification",
                }
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_CREATED
    get_attributes.assert_not_called()


def test_v1_create_annotations__attribute_not_in_dataset(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, collection_name="images")
    other = create_collection(session=db_session, collection_name="other")
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    parked = AttributeTable(dataset_id=collection.dataset_id, name="parked")
    other_parked = AttributeTable(dataset_id=other.dataset_id, name="parked")
    db_session.add_all([parked, other_parked])
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    other_yes = AttributeOptionTable(attribute_id=other_parked.attribute_id, name="yes", position=0)
    db_session.add_all([yes, other_yes])
    db_session.commit()

    response = test_client.post(
        f"/api/v1/collections/{collection.collection_id}/annotations:create",
        json={
            "annotations": [
                {
                    "parent_sample_id": str(image.sample_id),
                    "annotation_label_id": str(label.annotation_label_id),
                    "annotation_type": "classification",
                    "attribute_values": [
                        {
                            "attribute_id": str(parked.attribute_id),
                            "attribute_option_id": str(yes.attribute_option_id),
                        }
                    ],
                },
                {
                    "parent_sample_id": str(image.sample_id),
                    "annotation_label_id": str(label.annotation_label_id),
                    "annotation_type": "classification",
                    "attribute_values": [
                        {
                            "attribute_id": str(other_parked.attribute_id),
                            "attribute_option_id": str(other_yes.attribute_option_id),
                        }
                    ],
                },
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": f"Attribute {other_parked.attribute_id} is not in the dataset."
    }
    # One bad value stores nothing, also not the first annotation.
    assert db_session.exec(select(AnnotationBaseTable)).all() == []
    assert db_session.exec(select(AttributeValueTable)).all() == []


def test_v1_create_annotations__attribute_values_on_forbidden_sample(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    parked = AttributeTable(dataset_id=collection.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    app.dependency_overrides[sample_write_check.get_sample_write_check] = DenyAllSamples

    response = test_client.post(
        f"/api/v1/collections/{collection.collection_id}/annotations:create",
        json={
            "annotations": [
                {
                    "parent_sample_id": str(image.sample_id),
                    "annotation_label_id": str(label.annotation_label_id),
                    "annotation_type": "classification",
                    "attribute_values": [
                        {
                            "attribute_id": str(parked.attribute_id),
                            "attribute_option_id": str(yes.attribute_option_id),
                        }
                    ],
                }
            ]
        },
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert db_session.exec(select(AnnotationBaseTable)).all() == []
    assert db_session.exec(select(AttributeValueTable)).all() == []


@pytest.mark.parametrize(
    ("is_foreign_parent", "is_foreign_covered", "is_foreign_class"),
    [(True, False, False), (False, True, False), (False, False, True)],
    ids=["parent sample", "covered sample", "annotation class"],
)
def test_v1_create_annotations__not_in_collection(
    test_client: TestClient,
    db_session: Session,
    is_foreign_parent: bool,
    is_foreign_covered: bool,
    is_foreign_class: bool,
) -> None:
    collection_id = create_collection(session=db_session, collection_name="a").collection_id
    other_collection_id = create_collection(session=db_session, collection_name="b").collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    other_image = create_image(session=db_session, collection_id=other_collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    other_label = create_annotation_label(
        session=db_session, root_collection_id=other_collection_id
    )
    parent = other_image if is_foreign_parent else image
    covered = other_image if is_foreign_covered else image
    annotation_class = other_label if is_foreign_class else label
    annotation = {
        "annotation_label_id": str(annotation_class.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(parent.sample_id),
    }
    body = {"annotations": [annotation], "covered_sample_ids": [str(covered.sample_id)]}

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create", json=body
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_session, parent_sample_ids=[image.sample_id, other_image.sample_id]
    )
    assert annotations == []


@pytest.mark.parametrize("is_missing", [False, True], ids=["other dataset", "missing"])
def test_v1_create_annotations__object_track_not_in_dataset(
    test_client: TestClient, db_session: Session, is_missing: bool
) -> None:
    collection_id = create_collection(session=db_session, collection_name="a").collection_id
    other_dataset_id = create_collection(session=db_session, collection_name="b").dataset_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    (other_track_id,) = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=other_dataset_id)],
    )
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(image.sample_id),
        "object_track_id": str(MISSING_ID if is_missing else other_track_id),
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create",
        json={"annotations": [annotation]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_session, parent_sample_ids=[image.sample_id]
    )
    assert annotations == []


def test_v1_create_annotations__source_name_of_other_sample_type(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    collection_resolver.get_or_create_child_collection(
        session=db_session,
        collection_id=collection_id,
        sample_type=SampleType.VIDEO_FRAME,
        name="frames",
    )
    annotation = {
        "annotation_label_id": str(label.annotation_label_id),
        "annotation_type": "classification",
        "parent_sample_id": str(image.sample_id),
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:create",
        json={"annotations": [annotation], "collection_name": "frames"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_session, parent_sample_ids=[image.sample_id]
    )
    assert annotations == []


def test_v1_create_annotations__collection_not_found(test_client: TestClient) -> None:
    response = test_client.post(
        f"/api/v1/collections/{MISSING_ID}/annotations:create", json={"annotations": []}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_create_annotations__too_many_annotations(test_client: TestClient) -> None:
    annotation = {
        "annotation_label_id": str(MISSING_ID),
        "annotation_type": "classification",
        "parent_sample_id": str(MISSING_ID),
    }

    response = test_client.post(
        f"/api/v1/collections/{MISSING_ID}/annotations:create",
        json={"annotations": [annotation] * 1001},
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_delete_annotations(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    ).sample_id
    url = "/api/v1/annotations:delete"

    missing = test_client.post(url, json={"annotation_ids": [str(annotation_id), str(MISSING_ID)]})
    remaining = annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id])
    deleted = test_client.post(url, json={"annotation_ids": [str(annotation_id)]})

    assert missing.status_code == HTTP_STATUS_NOT_FOUND
    assert len(remaining) == 1
    assert deleted.status_code == HTTP_STATUS_NO_CONTENT
    assert annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id]) == []


def test_v1_delete_annotations__no_ids(test_client: TestClient) -> None:
    response = test_client.post("/api/v1/annotations:delete", json={"annotation_ids": []})

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_update_bounding_box(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=create_image(session=db_session, collection_id=collection_id).sample_id,
        annotation_label_id=label.annotation_label_id,
    ).sample_id

    response = test_client.post(
        f"/api/v1/annotations/{annotation_id}:updateBoundingBox",
        json={"x": 1, "y": 2, "width": 3, "height": 4},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    details = annotation.object_detection_details
    assert details is not None
    assert (details.x, details.y, details.width, details.height) == (1, 2, 3, 4)


def test_v1_update_segmentation_mask(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=create_image(session=db_session, collection_id=collection_id).sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data={"segmentation_mask": [1, 2]},
    ).sample_id

    response = test_client.post(
        f"/api/v1/annotations/{annotation_id}:updateSegmentationMask",
        json={"segmentation_mask": [5, 6]},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    assert annotation.segmentation_details is not None
    assert annotation.segmentation_details.segmentation_mask == [5, 6]


def test_v1_update_polygons(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=create_image(session=db_session, collection_id=collection_id).sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(0, 0), (4, 0), (4, 4)]],
    ).sample_id

    response = test_client.post(
        f"/api/v1/annotations/{annotation_id}:updatePolygons",
        json={"polygons": [[[1, 2], [9.5, 2], [9.5, 7]]]},
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    details = annotation.polygon_details
    assert details is not None
    assert details.polygons == [[[1, 2], [9.5, 2], [9.5, 7]]]
    assert (details.x, details.y, details.width, details.height) == (1, 2, 9, 5)


def test_v1_update_polygons__invalid(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=create_image(session=db_session, collection_id=collection_id).sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(0, 0), (4, 0), (4, 4)]],
    ).sample_id

    response = test_client.post(
        f"/api/v1/annotations/{annotation_id}:updatePolygons",
        json={"polygons": [[[0, 0], [4, 0]]]},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    assert annotation.polygon_details is not None
    assert annotation.polygon_details.polygons == [[[0, 0], [4, 0], [4, 4]]]


def test_v1_delete_annotation_source(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="predictions",
    )
    source_id = annotation.annotation_collection_id
    url = f"/api/v1/collections/{collection_id}/annotation_sources"

    missing = test_client.post(f"{url}/{MISSING_ID}:delete")
    deleted = test_client.post(f"{url}/{source_id}:delete")

    assert missing.status_code == HTTP_STATUS_NOT_FOUND
    assert deleted.status_code == HTTP_STATUS_OK
    assert deleted.json() == {"deleted_annotation_count": 1}
    assert collection_resolver.get_by_id(session=db_session, collection_id=source_id) is None


def test_v1_get_covered_sequence_ids(test_client: TestClient, db_session: Session) -> None:
    sequence_id, group_ids = sequence_helpers.create_sequence_and_samples(
        session=db_session, sample_count=2
    )
    # Only the first group is in the sequence.
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=sequence_id,
        links=[SampleSequenceLinkCreate(sample_id=group_ids[0], seq_number=0)],
    )
    source_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id
    annotation_collection_coverage_resolver.add_many(
        session=db_session, annotation_collection_id=source_id, parent_sample_ids=group_ids
    )
    url = "/api/v1/annotation_sources/{}/covered_sequence_ids"

    covered = test_client.get(url.format(source_id))
    missing = test_client.get(url.format(MISSING_ID))

    assert covered.status_code == HTTP_STATUS_OK
    assert covered.json() == [str(sequence_id)]
    assert missing.status_code == HTTP_STATUS_OK
    assert missing.json() == []


def test_v1_validate_annotations(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    narrow = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/a.png",
        width=60,
        height=100,
    )
    wide = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/b.png",
        width=100,
        height=100,
    )
    # The box spans x from 50 to 70 and y from 0 to 10: out of bounds in the narrow image only.
    box = {"x": 50, "y": 0, "width": 20, "height": 10}
    out_of_bounds = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=narrow.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data=box,
        annotation_collection_name="predictions",
    )
    create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=wide.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data=box,
        annotation_collection_name="predictions",
    )

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:validate",
        json={"request": {}, "limit": None, "annotation_source": "predictions"},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {
        "degenerate_boxes": [],
        "out_of_bounds_boxes": [
            {"sample_id": str(narrow.sample_id), "annotation_id": str(out_of_bounds.sample_id)}
        ],
    }


def test_v1_validate_annotations__collection_not_found(test_client: TestClient) -> None:
    response = test_client.post(
        f"/api/v1/collections/{MISSING_ID}/annotations:validate",
        json={"request": {}, "annotation_source": "predictions"},
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_validate_annotations__unknown_annotation_source(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:validate",
        json={"request": {}, "annotation_source": "unknown"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Annotation source 'unknown' not found."}


def test_v1_validate_annotations__video_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/annotations:validate",
        json={"request": {}, "annotation_source": "predictions"},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Collection {collection_id} is not an image collection."}
