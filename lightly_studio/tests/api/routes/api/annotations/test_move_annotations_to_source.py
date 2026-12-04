from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import HTTP_STATUS_BAD_REQUEST, HTTP_STATUS_OK
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver, collection_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)


def test_move_annotations_to_source(db_session: Session, test_client: TestClient) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    (prediction,) = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                confidence=0.9,
            )
        ],
        collection_name="predictions",
    )
    gt_id = collection_resolver.get_or_create_child_collection(
        session=db_session,
        collection_id=collection.collection_id,
        sample_type=SampleType.ANNOTATION,
        name="gt",
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/annotations/move_to_source",
        json={
            "annotation_ids": [str(prediction.sample_id)],
            "target_annotation_collection_id": str(gt_id),
        },
    )

    assert response.status_code == HTTP_STATUS_OK
    (new_id,) = response.json()["annotation_ids"]
    moved = annotation_resolver.get_by_id(session=db_session, annotation_id=new_id)
    assert moved is not None
    assert moved.annotation_collection_id == gt_id


def test_move_annotations_to_source__target_is_not_an_annotation_source(
    db_session: Session, test_client: TestClient
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    (prediction,) = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id, annotation_label_id=label.annotation_label_id
            )
        ],
        collection_name="predictions",
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/annotations/move_to_source",
        json={
            "annotation_ids": [str(prediction.sample_id)],
            "target_annotation_collection_id": str(collection.collection_id),
        },
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
