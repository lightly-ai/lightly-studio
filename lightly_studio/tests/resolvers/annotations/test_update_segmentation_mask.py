"""Tests for updating segmentation mask of annotation segmentation mask."""

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation_label,
    create_collection,
    create_image,
    get_change_history,
)


def test_update_segmentation_mask(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    collection_id = collection.collection_id

    car_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="car",
    )

    image = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample2.png",
    )

    annotation_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=image.sample_id,
                annotation_label_id=car_label.annotation_label_id,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                x=50,
                y=50,
                width=20,
                height=20,
                segmentation_mask=[0, 2, 4, 6, 8],
            )
        ],
    )[0]

    annotation = annotation_resolver.update_segmentation_mask(
        session=db_session, annotation_id=annotation_id, segmentation_mask=[1, 2, 3, 4]
    )

    assert annotation.sample_id == annotation_id
    assert annotation.segmentation_details is not None
    assert annotation.segmentation_details.segmentation_mask == [1, 2, 3, 4]


def test_update_segmentation_mask__unsupported_annotation_type(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    collection_id = collection.collection_id

    car_label = create_annotation_label(
        session=db_session,
        root_collection_id=collection_id,
        label_name="car",
    )

    image = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample2.png",
    )

    annotation_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=image.sample_id,
                annotation_label_id=car_label.annotation_label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                x=50,
                y=50,
                width=20,
                height=20,
            )
        ],
    )[0]

    with pytest.raises(ValueError, match=r"Annotation type does not support segmentation mask."):
        annotation_resolver.update_segmentation_mask(
            session=db_session, annotation_id=annotation_id, segmentation_mask=[1, 2, 3, 4]
        )


def test_update_segmentation_mask__records_change(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image = create_image(session=db_session, collection_id=collection_id)
    [annotation_id] = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                x=50,
                y=50,
                width=20,
                height=20,
                segmentation_mask=[0, 5, 3, 2],
            )
        ],
    )

    annotation_resolver.update_segmentation_mask(
        session=db_session, annotation_id=annotation_id, segmentation_mask=[1, 4, 2, 3]
    )

    [update] = get_change_history(
        session=db_session,
        owner_sample_id=image.sample_id,
        action_type="annotation.update_geometry",
    )
    [record] = update.records
    assert record.before is not None
    assert record.after is not None
    assert record.before["segmentation_mask"] == [0, 5, 3, 2]
    assert record.after["segmentation_mask"] == [1, 4, 2, 3]
