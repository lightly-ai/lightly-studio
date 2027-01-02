"""Tests for the get_parent_sample_ids_with_object_tracks resolver."""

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


def test_get_parent_sample_ids_with_object_tracks(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    image_c = create_image(session=db_session, collection_id=collection_id, file_path_abs="/c.png")
    image_d = create_image(session=db_session, collection_id=collection_id, file_path_abs="/d.png")
    track_id, other_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=2, dataset_id=collection.dataset_id),
        ],
    )
    annotations = create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=image_b.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=image_c.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=other_track_id,
            ),
            AnnotationDetails(
                sample_id=image_d.sample_id,
                annotation_label_id=label.annotation_label_id,
            ),
        ],
    )

    annotation_id_by_image_id = {
        annotation.parent_sample_id: annotation.sample_id for annotation in annotations
    }

    parent_sample_ids = annotation_resolver.get_parent_sample_ids_with_object_tracks(
        session=db_session,
        annotation_ids=[
            annotation_id_by_image_id[image_a.sample_id],
            annotation_id_by_image_id[image_d.sample_id],
            uuid4(),
        ],
    )

    assert parent_sample_ids == {image_a.sample_id, image_b.sample_id, image_d.sample_id}
