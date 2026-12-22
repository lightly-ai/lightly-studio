"""Tests for segmentation mask decoding."""

from __future__ import annotations

import numpy as np
import pytest
from numpy.typing import NDArray
from sqlmodel import Session

from lightly_studio.evaluation import segmentation_mask_decoding
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.polygon import Polygons
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)

LEFT_SQUARE = [[(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]]
MIDDLE_SQUARE = [[(1.0, 0.0), (3.0, 0.0), (3.0, 2.0), (1.0, 2.0)]]


def test_decode_binary_mask__rle_mask(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(
        session=db_session, collection_id=collection.collection_id, width=4, height=2
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data={"x": 0, "y": 0, "width": 4, "height": 1, "segmentation_mask": [0, 4, 4]},
    )

    mask = segmentation_mask_decoding.decode_binary_mask(annotation=annotation, width=4, height=2)

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.tolist() == [[True, True, True, True], [False, False, False, False]]


def test_decode_binary_mask__returns_none_without_details(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
    )

    assert (
        segmentation_mask_decoding.decode_binary_mask(annotation=annotation, width=4, height=2)
        is None
    )


def test_decode_binary_mask__returns_none_without_mask(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(
        session=db_session, collection_id=collection.collection_id, width=4, height=2
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data={"x": 0, "y": 0, "width": 4, "height": 1, "segmentation_mask": None},
    )
    assert annotation.segmentation_details is not None

    assert (
        segmentation_mask_decoding.decode_binary_mask(annotation=annotation, width=4, height=2)
        is None
    )


def test_decode_binary_mask__raises_on_shape_mismatch(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(
        session=db_session, collection_id=collection.collection_id, width=4, height=2
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data={"x": 0, "y": 0, "width": 4, "height": 1, "segmentation_mask": [0, 4]},
    )

    with pytest.raises(ValueError, match="RLE decodes to 4 pixels"):
        segmentation_mask_decoding.decode_binary_mask(annotation=annotation, width=4, height=2)


def test_decode_binary_mask__polygon(db_session: Session) -> None:
    mask = _decode_polygons(db_session=db_session, width=4, height=2, polygons=LEFT_SQUARE)

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[1, 1, 0, 0], [1, 1, 0, 0]]


def test_decode_binary_mask__multi_part_polygon(db_session: Session) -> None:
    mask = _decode_polygons(
        db_session=db_session,
        width=4,
        height=2,
        polygons=[
            [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            [(3.0, 1.0), (4.0, 1.0), (4.0, 2.0), (3.0, 2.0)],
        ],
    )

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[1, 0, 0, 0], [0, 0, 0, 1]]


def test_decode_binary_mask__clips_polygon_to_image(db_session: Session) -> None:
    mask = _decode_polygons(
        db_session=db_session,
        width=4,
        height=2,
        polygons=[[(2.0, 0.0), (6.0, 0.0), (6.0, 2.0), (2.0, 2.0)]],
    )

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[0, 0, 1, 1], [0, 0, 1, 1]]


def test_decode_binary_mask__off_image_polygon_is_empty(db_session: Session) -> None:
    mask = _decode_polygons(
        db_session=db_session,
        width=4,
        height=2,
        polygons=[[(10.0, 10.0), (12.0, 10.0), (12.0, 12.0), (10.0, 12.0)]],
    )

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[0, 0, 0, 0], [0, 0, 0, 0]]


def test_decode_binary_mask__triangle(db_session: Session) -> None:
    mask = _decode_polygons(
        db_session=db_session, width=4, height=2, polygons=[[(0.0, 0.0), (4.0, 0.0), (0.0, 2.0)]]
    )

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[1, 1, 1, 0], [1, 0, 0, 0]]


def test_decode_binary_mask__overlapping_parts_are_unioned(db_session: Session) -> None:
    mask = _decode_polygons(
        db_session=db_session, width=4, height=2, polygons=LEFT_SQUARE + MIDDLE_SQUARE
    )

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[1, 1, 1, 0], [1, 1, 1, 0]]


def test_decode_binary_mask__sub_pixel_polygon_with_pixel_center(db_session: Session) -> None:
    mask = _decode_polygons(
        db_session=db_session,
        width=4,
        height=2,
        polygons=[[(0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)]],
    )

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[1, 0, 0, 0], [0, 0, 0, 0]]


def test_decode_binary_mask__sub_pixel_polygon_without_pixel_center(db_session: Session) -> None:
    mask = _decode_polygons(
        db_session=db_session,
        width=4,
        height=2,
        polygons=[[(0.1, 0.1), (0.4, 0.1), (0.4, 0.4), (0.1, 0.4)]],
    )

    assert mask is not None
    assert mask.dtype == np.bool_
    assert mask.astype(int).tolist() == [[0, 0, 0, 0], [0, 0, 0, 0]]


def _decode_polygons(
    db_session: Session, polygons: Polygons, width: int, height: int
) -> NDArray[np.bool_] | None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(
        session=db_session, collection_id=collection.collection_id, width=width, height=height
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=polygons,
    )
    return segmentation_mask_decoding.decode_binary_mask(
        annotation=annotation, width=width, height=height
    )
