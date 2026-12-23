from __future__ import annotations

from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import object_track_resolver
from lightly_studio.services import object_track_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)
from tests.write_recorder.helpers import ListRecorder


def test_update_parent_track(db_session: Session, list_recorder: ListRecorder) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    new_parent_id, track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=number, dataset_id=collection.dataset_id)
            for number in (1, 2)
        ],
    )
    [child_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=3,
                dataset_id=collection.dataset_id,
                parent_object_track_id=track_id,
            )
        ],
    )
    annotations = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=object_track_id,
            )
            for object_track_id in (new_parent_id, track_id, child_id)
        ],
    )
    _, in_track_id, in_child_id = (annotation.sample_id for annotation in annotations)

    track = object_track_service.update_parent_track(
        session=db_session,
        dataset_id=collection.dataset_id,
        object_track_id=track_id,
        parent_object_track_id=new_parent_id,
    )

    assert track is not None
    assert track.parent_object_track_id == new_parent_id
    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_TRACK
    assert action.changed_ids == {EntityType.ANNOTATION: {in_track_id, in_child_id}}


def test_update_parent_track__missing_track(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session)

    track = object_track_service.update_parent_track(
        session=db_session,
        dataset_id=collection.dataset_id,
        object_track_id=UUID("00000000-0000-0000-0000-000000000001"),
        parent_object_track_id=None,
    )

    assert track is None
    assert list_recorder.actions == []


def test_update_parent_track__other_dataset_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session, collection_name="first")
    other_collection = create_collection(session=db_session, collection_name="second")
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )

    track = object_track_service.update_parent_track(
        session=db_session,
        dataset_id=other_collection.dataset_id,
        object_track_id=track_id,
        parent_object_track_id=None,
    )

    assert track is None
    assert list_recorder.actions == []


def test_update_parent_track__same_parent_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session)
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )

    track = object_track_service.update_parent_track(
        session=db_session,
        dataset_id=collection.dataset_id,
        object_track_id=track_id,
        parent_object_track_id=None,
    )

    assert track is not None
    assert track.object_track_id == track_id
    assert list_recorder.actions == []


def test_update_parent_track__same_parent_in_another_dataset(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    other_dataset = create_collection(session=db_session, collection_name="other")
    [parent_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=other_dataset.dataset_id)],
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=2,
                dataset_id=dataset.dataset_id,
                parent_object_track_id=parent_id,
            )
        ],
    )

    with pytest.raises(ValueError, match="Parent track not found in the dataset"):
        object_track_service.update_parent_track(
            session=db_session,
            dataset_id=dataset.dataset_id,
            object_track_id=track_id,
            parent_object_track_id=parent_id,
        )
