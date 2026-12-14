from __future__ import annotations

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


def test_get_ids_in_same_tracks(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    track_a, track_b = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=2, dataset_id=collection.dataset_id),
        ],
    )
    first_a, second_a, only_b, no_track = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            )
            for track_id in (track_a, track_a, track_b, None)
        ],
    )

    ids = annotation_resolver.get_ids_in_same_tracks(
        session=db_session, annotation_ids=[first_a.sample_id, no_track.sample_id]
    )

    assert ids == {first_a.sample_id, second_a.sample_id}
    assert only_b.sample_id not in ids


def test_get_ids_in_same_tracks__no_ids(db_session: Session) -> None:
    assert (
        annotation_resolver.get_ids_in_same_tracks(session=db_session, annotation_ids=[]) == set()
    )
