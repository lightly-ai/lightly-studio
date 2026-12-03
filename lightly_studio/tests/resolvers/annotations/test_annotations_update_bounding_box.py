from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio import AnnotationType
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import (
    BoundingBoxCoordinates,
)
from tests.conftest import AnnotationsTestData
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
    get_annotation_by_type,
    get_change_history,
)


def test_update_bounding_box__object_detection(
    db_session: Session,
    annotations_test_data: AnnotationsTestData,  # noqa: ARG001
) -> None:
    """Test updating bounding box coordinates for object detection annotation."""
    annotations = annotation_resolver.get_all(db_session).annotations
    obj_det_annotation = get_annotation_by_type(
        annotations=annotations, annotation_type=AnnotationType.OBJECT_DETECTION
    )
    annotation_id = obj_det_annotation.sample_id

    new_coordinates = BoundingBoxCoordinates(
        x=11,
        y=22,
        width=111,
        height=222,
    )

    # Check if the updated annotation is properly returned.
    updated_annotation = annotation_resolver.update_bounding_box(
        db_session, annotation_id, new_coordinates
    )
    assert updated_annotation.object_detection_details is not None
    assert updated_annotation.object_detection_details.x == 11
    assert updated_annotation.object_detection_details.y == 22
    assert updated_annotation.object_detection_details.width == 111
    assert updated_annotation.object_detection_details.height == 222

    # Verify the change persisted in the database.
    updated_obj_det_annotation = annotation_resolver.get_by_id(db_session, annotation_id)
    assert updated_obj_det_annotation is not None
    assert updated_obj_det_annotation.object_detection_details is not None
    assert updated_obj_det_annotation.object_detection_details.x == 11
    assert updated_obj_det_annotation.object_detection_details.y == 22
    assert updated_obj_det_annotation.object_detection_details.width == 111
    assert updated_obj_det_annotation.object_detection_details.height == 222


def test_update_bounding_box__segmentation_mask(
    db_session: Session,
    annotations_test_data: AnnotationsTestData,  # noqa: ARG001
) -> None:
    """Test updating bounding box coordinates for segmentation mask annotation."""
    annotations = annotation_resolver.get_all(db_session).annotations
    inst_segm_annotation = get_annotation_by_type(
        annotations=annotations, annotation_type=AnnotationType.SEGMENTATION_MASK
    )
    annotation_id = inst_segm_annotation.sample_id

    new_coordinates = BoundingBoxCoordinates(
        x=11,
        y=22,
        width=111,
        height=222,
    )

    # Check if the updated annotation is properly returned.
    updated_annotation = annotation_resolver.update_bounding_box(
        db_session, annotation_id, new_coordinates
    )
    assert updated_annotation.segmentation_details is not None
    assert updated_annotation.segmentation_details.x == 11
    assert updated_annotation.segmentation_details.y == 22
    assert updated_annotation.segmentation_details.width == 111
    assert updated_annotation.segmentation_details.height == 222

    # Verify the change persisted in the database.
    updated_inst_segm_annotation = annotation_resolver.get_by_id(db_session, annotation_id)
    assert updated_inst_segm_annotation is not None
    assert updated_inst_segm_annotation.segmentation_details is not None
    assert updated_inst_segm_annotation.segmentation_details.x == 11
    assert updated_inst_segm_annotation.segmentation_details.y == 22
    assert updated_inst_segm_annotation.segmentation_details.width == 111
    assert updated_inst_segm_annotation.segmentation_details.height == 222


def test_update_bounding_box__classification(
    db_session: Session,
    annotations_test_data: AnnotationsTestData,  # noqa: ARG001
) -> None:
    """Test updating bounding box coordinates for classification annotation."""
    annotations = annotation_resolver.get_all(db_session).annotations
    classification_annotation = annotations[0]
    annotation_id = classification_annotation.sample_id

    new_coordinates = BoundingBoxCoordinates(
        x=10,
        y=20,
        width=100,
        height=200,
    )

    with pytest.raises(ValueError, match=r"Annotation type does not support bounding boxes."):
        annotation_resolver.update_bounding_box(db_session, annotation_id, new_coordinates)


def test_update_bounding_box__invalid_annotation_id(
    db_session: Session,
) -> None:
    """Test updating bounding box with an invalid annotation ID."""
    invalid_annotation_id = UUID("00000000-0000-0000-0000-000000000000")
    new_coordinates = BoundingBoxCoordinates(
        x=10,
        y=20,
        width=100,
        height=200,
    )

    with pytest.raises(ValueError, match=f"Annotation with ID {invalid_annotation_id} not found."):
        annotation_resolver.update_bounding_box(db_session, invalid_annotation_id, new_coordinates)


def test_update_bounding_box__polygon_rejected(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image = create_image(session=db_session, collection_id=collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(0, 0), (2, 0), (2, 2)]],
    )

    with pytest.raises(ValueError, match=r"Edit its vertices instead."):
        annotation_resolver.update_bounding_box(
            session=db_session,
            annotation_id=annotation.sample_id,
            coordinates=BoundingBoxCoordinates(x=10, y=20, width=100, height=200),
        )

    stored = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation.sample_id)
    assert stored is not None
    assert stored.polygon_details is not None
    assert stored.polygon_details.width == 2


def test_update_bounding_box__records_change(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image = create_image(session=db_session, collection_id=collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 50, "y": 50, "width": 20, "height": 20},
    )

    annotation_resolver.update_bounding_box(
        session=db_session,
        annotation_id=annotation.sample_id,
        coordinates=BoundingBoxCoordinates(x=11, y=22, width=111, height=222),
    )

    [history] = get_change_history(
        session=db_session,
        owner_sample_id=image.sample_id,
        action_type="annotation.update_geometry",
    )
    [record] = history.records
    assert record.before is not None
    assert record.after is not None
    assert (record.before["x"], record.before["width"]) == (50, 20)
    assert (record.after["x"], record.after["width"]) == (11, 111)


def test_update_bounding_box__polygon_rejected_records_nothing(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image = create_image(session=db_session, collection_id=collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(0, 0), (2, 0), (2, 2)]],
    )

    with pytest.raises(ValueError, match=r"Edit its vertices instead."):
        annotation_resolver.update_bounding_box(
            session=db_session,
            annotation_id=annotation.sample_id,
            coordinates=BoundingBoxCoordinates(x=10, y=20, width=100, height=200),
        )

    history = get_change_history(
        session=db_session,
        owner_sample_id=image.sample_id,
        action_type="annotation.update_geometry",
    )
    assert history == []
