"""Tests for get_with_class_name_by_id resolver."""

from __future__ import annotations

from uuid import uuid4

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import object_track_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_get_with_class_name_by_id(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    parent_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]
    track_id, other_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=2,
                dataset_id=collection.dataset_id,
                parent_object_track_id=parent_id,
            ),
            ObjectTrackCreate(object_track_number=3, dataset_id=collection.dataset_id),
        ],
    )
    # The class name of a track is its lowest label name: "dog" before "zebra".
    for label_name, object_track_id in [
        ("zebra", track_id),
        ("dog", track_id),
        ("cat", other_track_id),
    ]:
        label = create_annotation_label(
            session=db_session,
            root_collection_id=collection.collection_id,
            label_name=label_name,
        )
        image = create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs=f"/path/to/{label_name}.png",
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        object_track_resolver.add_annotation_to_object_track(
            session=db_session,
            annotation_id=annotation.sample_id,
            object_track_id=object_track_id,
        )

    result = object_track_resolver.get_with_class_name_by_id(
        session=db_session, object_track_id=track_id
    )

    assert result is not None
    assert result.object_track_id == track_id
    assert result.object_track_number == 2
    assert result.annotation_class_name == "dog"
    assert result.parent_object_track_id == parent_id


def test_get_with_class_name_by_id__without_annotations(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]

    result = object_track_resolver.get_with_class_name_by_id(
        session=db_session, object_track_id=track_id
    )

    assert result is not None
    assert result.object_track_number == 1
    assert result.annotation_class_name is None


def test_get_with_class_name_by_id__not_found(db_session: Session) -> None:
    result = object_track_resolver.get_with_class_name_by_id(
        session=db_session, object_track_id=uuid4()
    )

    assert result is None
