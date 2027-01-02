"""Tests for the get_parent_sample_ids_by_object_track_ids resolver."""

from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)


def test_get_parent_sample_ids_by_object_track_ids(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    image_c = create_image(session=db_session, collection_id=collection_id, file_path_abs="/c.png")
    track_a_id, track_b_id, track_c_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=number, dataset_id=collection.dataset_id)
            for number in [1, 2, 3]
        ],
    )
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            )
            for image, track_id in [
                (image_a, track_a_id),
                (image_b, track_b_id),
                (image_c, track_c_id),
            ]
        ],
    )

    parent_sample_ids = annotation_resolver.get_parent_sample_ids_by_object_track_ids(
        session=db_session, object_track_ids=[track_a_id, track_b_id, uuid4()]
    )

    assert parent_sample_ids == {image_a.sample_id, image_b.sample_id}
