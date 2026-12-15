"""Tests for update_annotations service method."""

from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.change_log.action_type import AnnotationAction
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.collection import CollectionCreate, SampleType
from lightly_studio.models.evaluation_run import EvaluationRunCreate, EvaluationTaskType
from lightly_studio.resolvers import (
    annotation_resolver,
    collection_resolver,
    evaluation_run_resolver,
    object_track_resolver,
)
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import BoundingBoxCoordinates
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service.update_annotation import AnnotationUpdate
from tests.change_log.helpers import ListRecorder
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)
from tests.resolvers.video.helpers import VideoStub, create_video

pytestmark = pytest.mark.usefixtures("list_recorder")


def test_update_annotations__updates_label_for_all_track_annotations(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    """Updating one annotation label updates all track siblings."""
    collection = create_collection(session=db_session)
    root_collection_id = collection.collection_id

    label_before = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="a"
    )
    label_after = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="b"
    )

    img_1 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/1.png"
    )
    img_2 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/2.png"
    )
    img_3 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/3.png"
    )

    track_ids = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=2, dataset_id=collection.dataset_id),
        ],
    )
    assert len(track_ids) == 2
    track_a, track_b = track_ids
    annotations = create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=img_1.sample_id,
                annotation_label_id=label_before.annotation_label_id,
                object_track_id=track_a,
            ),
            AnnotationDetails(
                sample_id=img_2.sample_id,
                annotation_label_id=label_before.annotation_label_id,
                object_track_id=track_a,
            ),
            AnnotationDetails(
                sample_id=img_3.sample_id,
                annotation_label_id=label_before.annotation_label_id,
                object_track_id=track_b,
            ),
        ],
    )
    track_a_annotations = [
        annotation for annotation in annotations if annotation.object_track_id == track_a
    ]
    track_b_annotations = [
        annotation for annotation in annotations if annotation.object_track_id == track_b
    ]
    assert len(track_a_annotations) == 2
    annotation_id = track_a_annotations[0].sample_id
    sibling_id = track_a_annotations[1].sample_id
    outside_id = track_b_annotations[0].sample_id
    updated = annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation_id,
                collection_id=root_collection_id,
                label_name=label_after.annotation_label_name,
            )
        ],
    )

    assert len(updated) == 1
    assert updated[0].sample_id == annotation_id
    assert updated[0].annotation_label_id == label_after.annotation_label_id

    sibling_after_update = annotation_resolver.get_by_id(db_session, sibling_id)
    assert sibling_after_update is not None
    assert sibling_after_update.annotation_label_id == label_after.annotation_label_id

    outside_after = annotation_resolver.get_by_id(db_session, outside_id)
    assert outside_after is not None
    assert outside_after.annotation_label_id == label_before.annotation_label_id

    [block] = list_recorder.blocks
    assert block.action_type == AnnotationAction.UPDATE_LABEL
    assert block.annotation_ids == [annotation_id, sibling_id]


def test_update_annotations__marks_evaluation_run_stale(db_session: Session) -> None:
    image_collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=image_collection.collection_id)
    label = create_annotation_label(
        session=db_session,
        root_collection_id=image_collection.collection_id,
        label_name="cat",
    )
    pred_collection = collection_resolver.create(
        session=db_session,
        collection=CollectionCreate(
            name="pred",
            sample_type=SampleType.ANNOTATION,
            parent_collection_id=image_collection.collection_id,
        ),
    )
    gt_collection = create_collection(
        session=db_session,
        sample_type=SampleType.ANNOTATION,
        parent_collection_id=image_collection.collection_id,
    )
    annotation = create_annotation(
        session=db_session,
        collection_id=image_collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_collection_name="pred",
    )
    run = evaluation_run_resolver.create(
        session=db_session,
        evaluation_run_input=EvaluationRunCreate(
            name="run",
            gt_annotation_collection_id=gt_collection.collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=image_collection.dataset_id,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        ),
    )
    assert run.stale_since is None

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation.sample_id,
                collection_id=pred_collection.collection_id,
                label_name="dog",
            ),
        ],
    )

    refreshed = evaluation_run_resolver.get_by_id(session=db_session, evaluation_id=run.id)
    assert refreshed is not None
    assert refreshed.stale_since is not None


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

    [block] = list_recorder.blocks
    assert block.action_type == AnnotationAction.UPDATE_GEOMETRY
    assert block.annotation_ids == [annotation.sample_id]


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

    [block] = list_recorder.blocks
    assert block.annotation_ids == [first.sample_id, second.sample_id]


def test_update_annotations__label_and_geometry_is_a_general_update(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    annotation = _create_mask(session=db_session)

    annotations_service.update_annotations(
        session=db_session,
        annotation_updates=[
            AnnotationUpdate(
                annotation_id=annotation.sample_id,
                collection_id=annotation.annotation_collection_id,
                label_name="dog",
                segmentation_mask=[0, 9],
            )
        ],
    )

    [block] = list_recorder.blocks
    assert block.action_type == AnnotationAction.UPDATE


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

    assert list_recorder.blocks == []


def test_update_annotations__relabel_into_a_track_names_the_annotations_of_that_track(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )
    moved, in_track = create_annotations(
        session=db_session,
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
    # The update replaces the annotation objects, so keep their IDs.
    moved_id, in_track_id = moved.sample_id, in_track.sample_id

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

    [block] = list_recorder.blocks
    assert block.action_type == AnnotationAction.UPDATE
    assert block.annotation_ids == [moved_id, in_track_id]


def test_update_annotations__track_change_then_relabel_names_the_annotations_of_that_track(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )
    moved, in_track = create_annotations(
        session=db_session,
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
    # The update replaces the annotation objects, so keep their IDs.
    moved_id, in_track_id = moved.sample_id, in_track.sample_id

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

    [block] = list_recorder.blocks
    assert block.annotation_ids == [moved_id, in_track_id]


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

    [block] = list_recorder.blocks
    assert block.action_type == AnnotationAction.UPDATE_TRACK
    assert block.annotation_ids == [annotation_id]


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

    [block] = list_recorder.blocks
    assert block.action_type == AnnotationAction.UPDATE_TEMPORAL_SPAN


def test_update_annotations__names_an_annotation_once(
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
                bounding_box=BoundingBoxCoordinates(x=x, y=1, width=2, height=2),
            )
            for x in (1, 2)
        ],
    )

    [block] = list_recorder.blocks
    assert block.annotation_ids == [annotation_id]


def test_update_annotations__no_updates_records_nothing(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    assert annotations_service.update_annotations(session=db_session, annotation_updates=[]) == []
    assert list_recorder.blocks == []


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
