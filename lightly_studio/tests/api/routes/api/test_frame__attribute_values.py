"""Tests for the attribute values in the video frame responses."""

from __future__ import annotations

import sqlalchemy
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import object_track_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation,
    create_annotation_label,
    create_annotations,
    create_collection,
)
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


def test_video_frame_details(db_session: Session, test_client: TestClient) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=2.0, fps=1.0),
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    first, _ = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=first.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    first_response = test_client.get(
        f"/api/collections/{video.video_frames_collection_id}/frame/{video.frame_sample_ids[0]}"
    )
    second_response = test_client.get(
        f"/api/collections/{video.video_frames_collection_id}/frame/{video.frame_sample_ids[1]}"
    )

    assert first_response.json()["sample"]["annotations"][0]["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "set",
        }
    ]
    assert second_response.json()["sample"]["annotations"][0]["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "inherited",
        }
    ]


def test_video_frame_details__own_value_replaces_inherited(
    db_session: Session, test_client: TestClient
) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=2.0, fps=1.0),
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    first, second = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    db_session.add_all([fair, good])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=first.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=second.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    response = test_client.get(
        f"/api/collections/{video.video_frames_collection_id}/frame/{video.frame_sample_ids[1]}"
    )

    assert response.json()["sample"]["annotations"][0]["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(visibility.attribute_id), "name": "visibility"},
            "option": {"attribute_option_id": str(good.attribute_option_id), "name": "good"},
            "source": "set",
        }
    ]


def test_video_frame_details__query_count(
    db_session: Session, test_client: TestClient, mocker: MockerFixture
) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    cat = create_annotation_label(
        session=db_session, root_collection_id=dataset.collection_id, label_name="cat"
    )
    dog = create_annotation_label(
        session=db_session, root_collection_id=dataset.collection_id, label_name="dog"
    )
    car = create_annotation_label(
        session=db_session, root_collection_id=dataset.collection_id, label_name="car"
    )
    bus = create_annotation_label(
        session=db_session, root_collection_id=dataset.collection_id, label_name="bus"
    )
    # The video has 2 frames. The first has 1 box and 1 mask, the second has 2 of each.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=2.0, fps=1.0),
    )
    track_1, track_2, track_3, track_4 = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1),
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=2),
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=3),
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=4),
        ],
    )
    first_annotation, *_ = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=cat.annotation_label_id,
                object_track_id=track_1,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=dog.annotation_label_id,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                segmentation_mask=[1, 2, 3],
                object_track_id=track_2,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=cat.annotation_label_id,
                object_track_id=track_1,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=dog.annotation_label_id,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                segmentation_mask=[1, 2, 3],
                object_track_id=track_2,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=car.annotation_label_id,
                object_track_id=track_3,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=bus.annotation_label_id,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                segmentation_mask=[1, 2, 3],
                object_track_id=track_4,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=first_annotation.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()
    frame_url = f"/api/collections/{video.video_frames_collection_id}/frame"
    first_listener = mocker.Mock()
    second_listener = mocker.Mock()
    engine = db_session.get_bind()
    db_session.expunge_all()

    sqlalchemy.event.listen(engine, "before_cursor_execute", first_listener)
    try:
        first_response = test_client.get(f"{frame_url}/{video.frame_sample_ids[0]}")
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", first_listener)
    db_session.expunge_all()
    sqlalchemy.event.listen(engine, "before_cursor_execute", second_listener)
    try:
        second_response = test_client.get(f"{frame_url}/{video.frame_sample_ids[1]}")
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", second_listener)

    assert len(first_response.json()["sample"]["annotations"]) == 2
    assert len(second_response.json()["sample"]["annotations"]) == 4
    assert first_listener.call_count == second_listener.call_count


def test_video_frame_list__no_attribute_values(
    db_session: Session, test_client: TestClient, mocker: MockerFixture
) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 1 frame.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=1.0, fps=1.0),
    )
    create_annotation(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        sample_id=video.frame_sample_ids[0],
        annotation_label_id=label.annotation_label_id,
    )
    db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="parked"))
    db_session.commit()

    listener = mocker.Mock()
    engine = db_session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        response = test_client.post(
            f"/api/collections/{video.video_frames_collection_id}/frame/", json={}
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

    # The third argument of the listener is the SQL statement.
    assert not [call for call in listener.call_args_list if "attribute" in call.args[2]]
    assert response.json()["data"][0]["sample"]["annotations"][0]["attribute_values"] is None
