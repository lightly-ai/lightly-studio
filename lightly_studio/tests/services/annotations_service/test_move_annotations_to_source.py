from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver, collection_resolver
from lightly_studio.services import annotations_service
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)


def test_move_annotations_to_source(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    cat = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="cat"
    )
    box, polygon = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=cat.annotation_label_id,
                confidence=0.9,
                x=1,
                y=2,
                width=30,
                height=40,
            ),
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=cat.annotation_label_id,
                annotation_type=AnnotationType.POLYGON,
                confidence=0.8,
                polygons=[[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]],
            ),
        ],
        collection_name="predictions",
    )
    gt_id = _create_annotation_source(
        session=db_session, collection_id=collection.collection_id, name="gt"
    )
    original_ids = [box.sample_id, polygon.sample_id]

    new_ids = annotations_service.move_annotations_to_source(
        session=db_session,
        collection_id=collection.collection_id,
        annotation_ids=original_ids,
        target_annotation_collection_id=gt_id,
    )

    moved_box, moved_polygon = annotation_resolver.get_by_ids(
        session=db_session, annotation_ids=new_ids
    )
    assert moved_box.annotation_collection_id == gt_id
    assert moved_box.annotation_label_id == cat.annotation_label_id
    assert moved_box.parent_sample_id == image.sample_id
    assert moved_box.confidence is None
    assert moved_box.object_detection_details is not None
    assert (
        moved_box.object_detection_details.x,
        moved_box.object_detection_details.y,
        moved_box.object_detection_details.width,
        moved_box.object_detection_details.height,
    ) == (1, 2, 30, 40)
    assert moved_polygon.annotation_collection_id == gt_id
    assert moved_polygon.confidence is None
    assert moved_polygon.polygon_details is not None
    assert moved_polygon.polygon_details.polygons == [[[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]]]
    assert annotation_resolver.get_by_ids(session=db_session, annotation_ids=original_ids) == []


def test_move_annotations_to_source__unknown_annotation(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    gt_id = _create_annotation_source(
        session=db_session, collection_id=collection.collection_id, name="gt"
    )

    with pytest.raises(NotFoundError, match="do not exist"):
        annotations_service.move_annotations_to_source(
            session=db_session,
            collection_id=collection.collection_id,
            annotation_ids=[uuid4()],
            target_annotation_collection_id=gt_id,
        )


def test_move_annotations_to_source__target_of_other_collection(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    other_collection = create_collection(session=db_session)
    annotation_id = _create_prediction(session=db_session, collection_id=collection.collection_id)
    other_gt_id = _create_annotation_source(
        session=db_session, collection_id=other_collection.collection_id, name="gt"
    )

    with pytest.raises(ValueError, match="not an annotation source of this collection"):
        annotations_service.move_annotations_to_source(
            session=db_session,
            collection_id=collection.collection_id,
            annotation_ids=[annotation_id],
            target_annotation_collection_id=other_gt_id,
        )


def test_move_annotations_to_source__annotation_in_target_already(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    annotation_id = _create_prediction(session=db_session, collection_id=collection.collection_id)
    predictions = collection_resolver.get_annotation_source_by_name(
        session=db_session, dataset_collection_id=collection.collection_id, name="predictions"
    )
    assert predictions is not None

    with pytest.raises(ValueError, match="in the target annotation source already"):
        annotations_service.move_annotations_to_source(
            session=db_session,
            collection_id=collection.collection_id,
            annotation_ids=[annotation_id],
            target_annotation_collection_id=predictions.collection_id,
        )


def _create_prediction(session: Session, collection_id: UUID) -> UUID:
    image = create_image(session=session, collection_id=collection_id)
    label = create_annotation_label(session=session, root_collection_id=collection_id)
    (annotation,) = create_annotations(
        session=session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                confidence=0.9,
            )
        ],
        collection_name="predictions",
    )
    return annotation.sample_id


def _create_annotation_source(session: Session, collection_id: UUID, name: str) -> UUID:
    return collection_resolver.get_or_create_child_collection(
        session=session,
        collection_id=collection_id,
        sample_type=SampleType.ANNOTATION,
        name=name,
    )
