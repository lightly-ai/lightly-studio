"""Tests for the write block of the update_annotations service method."""

from __future__ import annotations

from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.resolvers import (
    object_track_resolver,
)
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service.update_annotation import AnnotationUpdate
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)
from tests.resolvers.video.helpers import VideoStub, create_video
from tests.write_recorder.helpers import ListRecorder


def test_update_annotations__box_and_mask_are_one_action(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    annotation = _create_mask(session=db_session)

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation.sample_id,
                collection_id=annotation.annotation_collection_id,
                bounding_box=BoundingBoxCoordinates(x=1, y=2, width=3, height=4),
                segmentation_mask=[0, 9],
            )
        ],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_GEOMETRY
    assert action.changed_ids == {EntityType.ANNOTATION: {annotation.sample_id}}


def test_update_annotations__several_updates_are_one_action(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    first = _create_mask(session=db_session)
    second = _create_mask(session=db_session)

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation.sample_id,
                collection_id=annotation.annotation_collection_id,
                segmentation_mask=[0, 9],
            )
            for annotation in (first, second)
        ],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_GEOMETRY
    assert action.changed_ids == {EntityType.ANNOTATION: {first.sample_id, second.sample_id}}
    # The first call names both, so that a recorder reads them in one query.
    assert set(action.calls[0].entity_ids) == {first.sample_id, second.sample_id}


def test_update_annotations__label_and_geometry_is_a_general_update(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    annotation = _create_mask(session=db_session)
    annotation_id = annotation.sample_id

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation_id,
                collection_id=annotation.annotation_collection_id,
                label_name="dog",
                segmentation_mask=[0, 9],
            )
        ],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE
    assert action.changed_ids == {EntityType.ANNOTATION: {annotation_id}}


def test_update_annotations__failed_update_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    annotation = _create_mask(session=db_session)

    with pytest.raises(ValueError, match="does not support polygons"):
        annotations_service.update_annotations(
            session=db_session,
            annotation_updates=[
                AnnotationUpdate(
                    annotation_id=annotation.sample_id,
                    collection_id=annotation.annotation_collection_id,
                    polygons=[[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]],
                )
            ],
        )

    assert list_recorder.actions == []


def test_update_annotations__relabel_into_a_track_names_the_annotations_of_that_track(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session)
    track_id, moved_id, in_track_id = _create_track_with_one_of_two_annotations(
        session=db_session, collection=collection
    )

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=moved_id,
                collection_id=collection.collection_id,
                label_name="dog",
                object_track_id=track_id,
                update_object_track=True,
            )
        ],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE
    assert action.changed_ids == {EntityType.ANNOTATION: {moved_id, in_track_id}}


def test_update_annotations__track_change_then_relabel_names_the_annotations_of_that_track(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session)
    track_id, moved_id, in_track_id = _create_track_with_one_of_two_annotations(
        session=db_session, collection=collection
    )

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=moved_id,
                collection_id=collection.collection_id,
                object_track_id=track_id,
                update_object_track=True,
            ),
            AnnotationUpdate(
                annotation_id=moved_id,
                collection_id=collection.collection_id,
                label_name="dog",
            ),
        ],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE
    assert action.changed_ids == {EntityType.ANNOTATION: {moved_id, in_track_id}}


def test_update_annotations__track_change(db_session: Session, list_recorder: ListRecorder) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    annotation_id = annotation.sample_id

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation_id,
                collection_id=collection.collection_id,
                object_track_id=track_id,
                update_object_track=True,
            )
        ],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_TRACK
    assert action.changed_ids == {EntityType.ANNOTATION: {annotation_id}}


def test_update_annotations__temporal_span(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=db_session, collection_id=collection.collection_id, video=VideoStub()
    )
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=video.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"start_time_s": 1.5, "end_time_s": 4.0},
    )

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation.sample_id,
                collection_id=collection.collection_id,
                start_time_s=2.5,
                end_time_s=8.0,
            )
        ],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_TEMPORAL_SPAN
    assert action.changed_ids == {EntityType.ANNOTATION: {annotation.sample_id}}


def test_update_annotations__no_updates_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    assert annotations_service.update_annotations(session=db_session, annotation_updates=[]) == []
    assert list_recorder.actions == []


def test_update_annotations__names_the_annotations_of_all_tracks_in_one_call(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collections = [create_collection(session=db_session) for _ in range(2)]
    tracks = [
        _create_track_with_one_of_two_annotations(session=db_session, collection=collection)
        for collection in collections
    ]

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=moved_id,
                collection_id=collection.collection_id,
                label_name="dog",
                object_track_id=track_id,
                update_object_track=True,
            )
            for collection, (track_id, moved_id, _) in zip(collections, tracks)
        ],
    )

    [action] = list_recorder.actions
    in_track_ids = {in_track_id for _, _, in_track_id in tracks}
    track_calls = [call for call in action.calls if in_track_ids & set(call.entity_ids)]
    assert len(track_calls) == 1
    assert in_track_ids <= action.changed_ids[EntityType.ANNOTATION]


def _create_mask(session: Session) -> AnnotationBaseTable:
    collection = create_collection(session=session)
    image = create_image(session=session, collection_id=collection.collection_id)
    label = create_annotation_label(session=session, root_collection_id=collection.collection_id)
    return create_annotation(
        session=session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data={"segmentation_mask": [0, 5]},
    )


def _create_track_with_one_of_two_annotations(
    session: Session, collection: CollectionTable
) -> tuple[UUID, UUID, UUID]:
    """Returns the IDs of a track, of an annotation outside it and of the annotation in it."""
    label = create_annotation_label(session=session, root_collection_id=collection.collection_id)
    image = create_image(session=session, collection_id=collection.collection_id)
    [track_id] = object_track_resolver.create_many(
        session=session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )
    outside, inside = create_annotations(
        session=session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=object_track_id,
            )
            for object_track_id in (None, track_id)
        ],
    )
    return track_id, outside.sample_id, inside.sample_id
