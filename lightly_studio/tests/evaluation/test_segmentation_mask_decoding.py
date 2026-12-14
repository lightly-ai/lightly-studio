"""Tests for segmentation mask decoding."""

from __future__ import annotations

import numpy as np
import pytest
from sqlmodel import Session

from lightly_studio.evaluation import segmentation_mask_decoding
from lightly_studio.models.annotation.annotation_base import AnnotationType
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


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
