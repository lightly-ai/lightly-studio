"""Tests for the get_parent_sample_ids resolver."""

from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)


def test_get_parent_sample_ids(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    image_c = create_image(session=db_session, collection_id=collection_id, file_path_abs="/c.png")
    a_1, a_2, b_1, _ = create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_a.sample_id, annotation_label_id=label.annotation_label_id
            ),
            AnnotationDetails(
                sample_id=image_a.sample_id, annotation_label_id=label.annotation_label_id
            ),
            AnnotationDetails(
                sample_id=image_b.sample_id, annotation_label_id=label.annotation_label_id
            ),
            AnnotationDetails(
                sample_id=image_c.sample_id, annotation_label_id=label.annotation_label_id
            ),
        ],
    )

    parent_sample_ids = annotation_resolver.get_parent_sample_ids(
        session=db_session, annotation_ids=[a_1.sample_id, a_2.sample_id, b_1.sample_id, uuid4()]
    )

    assert parent_sample_ids == {image_a.sample_id, image_b.sample_id}


def test_get_parent_sample_ids__no_ids(db_session: Session) -> None:
    assert annotation_resolver.get_parent_sample_ids(session=db_session, annotation_ids=[]) == set()
