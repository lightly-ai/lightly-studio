"""Tests for update_label_by_object_track_id resolver."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pytest_mock import MockerFixture
from sqlalchemy.sql.dml import Update
from sqlmodel import Session, select

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.change_log import ChangeActionTable, ChangeRecordTable
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)
from tests.resolvers.video.helpers import VideoStub, create_video


def test_update_label_by_object_track_id(db_session: Session) -> None:
    """All sibling annotations in the track receive the new label."""
    collection = create_collection(session=db_session)
    root_collection_id = collection.collection_id
    old_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="cat"
    )
    new_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="dog"
    )

    img_1 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/1.png"
    )
    img_2 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/2.png"
    )

    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]

    annotations = create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=img_1.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                object_track_id=track_id,
                x=10,
                y=20,
                width=30,
                height=40,
            ),
            AnnotationDetails(
                sample_id=img_2.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                object_track_id=track_id,
                x=50,
                y=60,
                width=70,
                height=80,
            ),
        ],
    )

    annotation_resolver.update_label_by_object_track_id(
        session=db_session,
        object_track_id=track_id,
        annotation_label_id=new_label.annotation_label_id,
    )

    updated_1 = annotation_resolver.get_by_id(
        session=db_session, annotation_id=annotations[0].sample_id
    )
    updated_2 = annotation_resolver.get_by_id(
        session=db_session, annotation_id=annotations[1].sample_id
    )

    assert updated_1 is not None
    assert updated_1.annotation_label_id == new_label.annotation_label_id
    assert updated_1.object_detection_details is not None
    assert updated_1.object_detection_details.x == 10
    assert updated_1.object_detection_details.y == 20
    assert updated_1.object_detection_details.width == 30
    assert updated_1.object_detection_details.height == 40

    assert updated_2 is not None
    assert updated_2.annotation_label_id == new_label.annotation_label_id
    assert updated_2.object_detection_details is not None
    assert updated_2.object_detection_details.x == 50
    assert updated_2.object_detection_details.y == 60
    assert updated_2.object_detection_details.width == 70
    assert updated_2.object_detection_details.height == 80


def test_update_label_by_object_track_id__invalid_label_raises_before_deleting_children(
    db_session: Session,
) -> None:
    """ValueError is raised and no child rows are deleted when the label does not exist."""
    collection = create_collection(session=db_session)
    root_collection_id = collection.collection_id
    label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="cat"
    )

    img = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/1.png"
    )

    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]

    annotations = create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=img.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
                x=10,
                y=20,
                width=30,
                height=40,
            ),
        ],
    )
    nonexistent_label_id = uuid4()

    with pytest.raises(ValueError, match=str(nonexistent_label_id)):
        annotation_resolver.update_label_by_object_track_id(
            session=db_session,
            object_track_id=track_id,
            annotation_label_id=nonexistent_label_id,
        )

    # Child rows must still be present — no data was deleted.
    unchanged = annotation_resolver.get_by_id(
        session=db_session, annotation_id=annotations[0].sample_id
    )
    assert unchanged is not None
    assert unchanged.annotation_label_id == label.annotation_label_id
    assert unchanged.object_detection_details is not None
    assert unchanged.object_detection_details.x == 10
    assert unchanged.object_detection_details.y == 20
    assert unchanged.object_detection_details.width == 30
    assert unchanged.object_detection_details.height == 40


def test_update_label_by_object_track_id__preserves_temporal_span(
    db_session: Session,
) -> None:
    """Temporal span data is not modified when the annotation label changes."""
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    root_collection_id = collection.collection_id
    old_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="cat"
    )
    new_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="dog"
    )

    video = create_video(session=db_session, collection_id=root_collection_id, video=VideoStub())

    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]

    annotations = create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                object_track_id=track_id,
                start_time_s=1.0,
                end_time_s=3.5,
            ),
        ],
    )

    annotation_resolver.update_label_by_object_track_id(
        session=db_session,
        object_track_id=track_id,
        annotation_label_id=new_label.annotation_label_id,
    )

    updated = annotation_resolver.get_by_id(
        session=db_session, annotation_id=annotations[0].sample_id
    )
    assert updated is not None
    assert updated.annotation_label_id == new_label.annotation_label_id
    assert updated.temporal_span_details is not None
    assert updated.temporal_span_details.start_time_s == 1.0
    assert updated.temporal_span_details.end_time_s == 3.5


def test_update_label_by_object_track_id__keeps_polygons(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    root_collection_id = collection.collection_id
    old_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="cat"
    )
    new_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="dog"
    )
    img_1 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/1.png"
    )
    img_2 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/2.png"
    )
    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]
    annotations = create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=img_1.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                annotation_type=AnnotationType.POLYGON,
                object_track_id=track_id,
                polygons=[[(1.5, 2.0), (11.0, 2.0), (11.0, 22.25)]],
            ),
            AnnotationDetails(
                sample_id=img_2.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                annotation_type=AnnotationType.POLYGON,
                object_track_id=track_id,
                polygons=[
                    [(30.0, 40.0), (50.0, 40.0), (50.0, 60.0)],
                    [(70.0, 80.0), (90.0, 80.0), (90.0, 100.0)],
                ],
            ),
        ],
    )

    annotation_resolver.update_label_by_object_track_id(
        session=db_session,
        object_track_id=track_id,
        annotation_label_id=new_label.annotation_label_id,
    )

    updated = [
        annotation_resolver.get_by_id(session=db_session, annotation_id=annotation.sample_id)
        for annotation in annotations
    ]
    assert [a.annotation_label_id for a in updated if a is not None] == [
        new_label.annotation_label_id,
        new_label.annotation_label_id,
    ]
    assert [
        a.polygon_details.polygons
        for a in updated
        if a is not None and a.polygon_details is not None
    ] == [
        [[[1.5, 2.0], [11.0, 2.0], [11.0, 22.25]]],
        [
            [[30.0, 40.0], [50.0, 40.0], [50.0, 60.0]],
            [[70.0, 80.0], [90.0, 80.0], [90.0, 100.0]],
        ],
    ]


def test_update_label_by_object_track_id__skips_annotations_already_on_new_label(
    db_session: Session,
) -> None:
    """Annotations that already carry the target label are left untouched."""
    collection = create_collection(session=db_session)
    root_collection_id = collection.collection_id
    old_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="cat"
    )
    new_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="dog"
    )

    img_1 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/1.png"
    )
    img_2 = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/2.png"
    )

    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]

    annotations = create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=img_1.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                object_track_id=track_id,
                x=10,
                y=20,
                width=30,
                height=40,
            ),
            AnnotationDetails(
                sample_id=img_2.sample_id,
                annotation_label_id=new_label.annotation_label_id,
                object_track_id=track_id,
                x=50,
                y=60,
                width=70,
                height=80,
            ),
        ],
    )

    annotation_resolver.update_label_by_object_track_id(
        session=db_session,
        object_track_id=track_id,
        annotation_label_id=new_label.annotation_label_id,
    )

    updated_1 = annotation_resolver.get_by_id(
        session=db_session, annotation_id=annotations[0].sample_id
    )
    updated_2 = annotation_resolver.get_by_id(
        session=db_session, annotation_id=annotations[1].sample_id
    )

    assert updated_1 is not None
    assert updated_1.annotation_label_id == new_label.annotation_label_id
    assert updated_1.object_detection_details is not None
    assert updated_1.object_detection_details.x == 10

    assert updated_2 is not None
    assert updated_2.annotation_label_id == new_label.annotation_label_id
    assert updated_2.object_detection_details is not None
    assert updated_2.object_detection_details.x == 50


def test_update_label_by_object_track_id__restores_child_rows_on_update_failure(
    db_session: Session, mocker: MockerFixture
) -> None:
    """Child rows are restored when the bulk UPDATE fails after the delete commit."""
    collection = create_collection(session=db_session)
    root_collection_id = collection.collection_id
    old_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="cat"
    )
    new_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="dog"
    )

    img = create_image(
        session=db_session, collection_id=root_collection_id, file_path_abs="/tmp/1.png"
    )

    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]

    annotations = create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=img.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                object_track_id=track_id,
                x=10,
                y=20,
                width=30,
                height=40,
            ),
        ],
    )

    original_execute = db_session.execute

    def execute_that_fails_on_update(statement: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(statement, Update):
            raise RuntimeError("simulated update failure")
        return original_execute(statement, *args, **kwargs)

    mocker.patch.object(db_session, "execute", side_effect=execute_that_fails_on_update)

    with pytest.raises(RuntimeError, match="simulated update failure"):
        annotation_resolver.update_label_by_object_track_id(
            session=db_session,
            object_track_id=track_id,
            annotation_label_id=new_label.annotation_label_id,
        )

    mocker.stopall()

    unchanged = annotation_resolver.get_by_id(
        session=db_session, annotation_id=annotations[0].sample_id
    )
    assert unchanged is not None
    assert unchanged.annotation_label_id == old_label.annotation_label_id
    assert unchanged.object_detection_details is not None
    assert unchanged.object_detection_details.x == 10
    assert unchanged.object_detection_details.y == 20
    assert unchanged.object_detection_details.width == 30
    assert unchanged.object_detection_details.height == 40


def test_update_label_by_object_track_id__one_action_per_track(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    root_collection_id = collection.collection_id
    old_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="cat"
    )
    new_label = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="dog"
    )
    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]
    images = [
        create_image(
            session=db_session, collection_id=root_collection_id, file_path_abs=f"/tmp/{i}.png"
        )
        for i in range(3)
    ]
    create_annotations(
        session=db_session,
        collection_id=root_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=old_label.annotation_label_id,
                object_track_id=track_id,
            )
            for image in images
        ],
    )

    annotation_resolver.update_label_by_object_track_id(
        session=db_session,
        object_track_id=track_id,
        annotation_label_id=new_label.annotation_label_id,
    )

    [action] = db_session.exec(
        select(ChangeActionTable).where(ChangeActionTable.action_type == "annotation.update_label")
    ).all()
    records = db_session.exec(
        select(ChangeRecordTable).where(ChangeRecordTable.action_id == action.action_id)
    ).all()
    assert len(records) == 3
    assert {record.after["annotation_label_id"] for record in records if record.after} == {
        str(new_label.annotation_label_id)
    }
