"""Tests for the attribute values in the details responses."""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers import annotation_resolver, group_resolver, object_track_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
    cuboid_create,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as sequence_helpers
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


def test_image_details(db_session: Session, test_client: TestClient) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    with_values = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    without_values = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    # `visibility` is created first, but inserted last.
    parked = AttributeTable(
        dataset_id=dataset.dataset_id,
        name="parked",
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )
    visibility = AttributeTable(
        dataset_id=dataset.dataset_id,
        name="visibility",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    db_session.add_all([parked, visibility])
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    db_session.add_all([yes, fair])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=with_values.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=with_values.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.commit()

    response = test_client.get(f"/api/images/{image.sample_id}")

    values = {
        annotation["sample_id"]: annotation["attribute_values"]
        for annotation in response.json()["annotations"]
    }
    assert values == {
        str(with_values.sample_id): [
            {
                "attribute": {"attribute_id": str(visibility.attribute_id), "name": "visibility"},
                "option": {"attribute_option_id": str(fair.attribute_option_id), "name": "fair"},
                "source": "set",
            },
            {
                "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
                "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
                "source": "set",
            },
        ],
        str(without_values.sample_id): [],
    }


def test_image_details__dataset_without_attributes(
    db_session: Session, test_client: TestClient
) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )

    response = test_client.get(f"/api/images/{image.sample_id}")

    [annotation] = response.json()["annotations"]
    assert annotation["attribute_values"] == []


def test_image_details__no_annotations(db_session: Session, test_client: TestClient) -> None:
    dataset = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=dataset.collection_id)

    response = test_client.get(f"/api/images/{image.sample_id}")

    assert response.json()["annotations"] == []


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
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 2 frames. The first has 1 annotation, the second has 3.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=2.0, fps=1.0),
    )
    track_1, track_2, track_3 = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1),
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=2),
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=3),
        ],
    )
    first_annotation, *_ = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_1,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_1,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_2,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_3,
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

    assert len(first_response.json()["sample"]["annotations"]) == 1
    assert len(second_response.json()["sample"]["annotations"]) == 3
    assert first_listener.call_count == second_listener.call_count


def test_tick_details(db_session: Session, test_client: TestClient) -> None:
    sequence = sequence_helpers.create_mcap_sequence(session=db_session)
    dataset_id = sequence.sequence_collection.dataset_id
    label = create_annotation_label(
        session=db_session, root_collection_id=sequence.group_collection.collection_id
    )
    first_tick_id, second_tick_id = group_resolver.create_many(
        session=db_session,
        collection_id=sequence.group_collection.collection_id,
        groups=[set(), set()],
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=first_tick_id, sequence_sample_id=sequence.sample_id, seq_number=0
        )
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=second_tick_id, sequence_sample_id=sequence.sample_id, seq_number=1
        )
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset_id, object_track_number=1)],
    )
    first_id, _ = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=sequence.group_collection.collection_id,
        annotations=[
            cuboid_create(
                parent_sample_id=first_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            cuboid_create(
                parent_sample_id=second_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=first_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    first_response = test_client.get(
        f"/datasets/{dataset_id}/mcap-sequences/{sequence.sample_id}/ticks/0"
    )
    second_response = test_client.get(
        f"/datasets/{dataset_id}/mcap-sequences/{sequence.sample_id}/ticks/1"
    )

    assert first_response.json()["annotations"][0]["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "set",
        }
    ]
    assert second_response.json()["annotations"][0]["attribute_values"] == [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "inherited",
        }
    ]


def test_tick_details__query_count(
    db_session: Session, test_client: TestClient, mocker: MockerFixture
) -> None:
    sequence = sequence_helpers.create_mcap_sequence(session=db_session)
    sequence_id = sequence.sample_id
    dataset_id = sequence.sequence_collection.dataset_id
    label = create_annotation_label(
        session=db_session, root_collection_id=sequence.group_collection.collection_id
    )
    first_tick_id, second_tick_id = group_resolver.create_many(
        session=db_session,
        collection_id=sequence.group_collection.collection_id,
        groups=[set(), set()],
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=first_tick_id, sequence_sample_id=sequence_id, seq_number=0
        )
    )
    db_session.add(
        SampleSequenceLinkTable(
            sample_id=second_tick_id, sequence_sample_id=sequence_id, seq_number=1
        )
    )
    track_1, track_2 = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(dataset_id=dataset_id, object_track_number=1),
            ObjectTrackCreate(dataset_id=dataset_id, object_track_number=2),
        ],
    )
    # The first tick has 1 annotation, the second has 2.
    annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=sequence.group_collection.collection_id,
        annotations=[
            cuboid_create(
                parent_sample_id=first_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_1,
            ),
            cuboid_create(
                parent_sample_id=second_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_1,
            ),
            cuboid_create(
                parent_sample_id=second_tick_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_2,
            ),
        ],
    )
    db_session.add(AttributeTable(dataset_id=dataset_id, name="parked"))
    db_session.commit()
    ticks_url = f"/datasets/{dataset_id}/mcap-sequences/{sequence_id}/ticks"
    first_listener = mocker.Mock()
    second_listener = mocker.Mock()
    engine = db_session.get_bind()
    db_session.expunge_all()

    sqlalchemy.event.listen(engine, "before_cursor_execute", first_listener)
    try:
        first_response = test_client.get(f"{ticks_url}/0")
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", first_listener)
    db_session.expunge_all()
    sqlalchemy.event.listen(engine, "before_cursor_execute", second_listener)
    try:
        second_response = test_client.get(f"{ticks_url}/1")
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", second_listener)

    assert len(first_response.json()["annotations"]) == 1
    assert len(second_response.json()["annotations"]) == 2
    assert first_listener.call_count == second_listener.call_count


def test_annotation_details(db_session: Session, test_client: TestClient) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=annotation.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()
    annotations_url = f"/api/collections/{dataset.collection_id}/annotations"

    response = test_client.get(f"{annotations_url}/{annotation.sample_id}")
    payload_response = test_client.get(f"{annotations_url}/payload/{annotation.sample_id}")

    expected_values = [
        {
            "attribute": {"attribute_id": str(parked.attribute_id), "name": "parked"},
            "option": {"attribute_option_id": str(yes.attribute_option_id), "name": "yes"},
            "source": "set",
        }
    ]
    assert response.json()["attribute_values"] == expected_values
    assert payload_response.json()["annotation"]["attribute_values"] == expected_values


def test_lists__no_attribute_values(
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
    annotation = create_annotation(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        sample_id=video.frame_sample_ids[0],
        annotation_label_id=label.annotation_label_id,
    )
    db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="parked"))
    db_session.commit()
    annotations_url = f"/api/collections/{annotation.sample.collection_id}/annotations"

    listener = mocker.Mock()
    engine = db_session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        frames = test_client.post(
            f"/api/collections/{video.video_frames_collection_id}/frame/", json={}
        )
        annotations = test_client.get(annotations_url)
        payloads = test_client.post(
            f"{annotations_url}/payload", json={"pagination": {"offset": 0, "limit": 10}}
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

    # The third argument of the listener is the SQL statement.
    assert not [call for call in listener.call_args_list if "attribute" in call.args[2]]
    assert frames.json()["data"][0]["sample"]["annotations"][0]["attribute_values"] is None
    assert annotations.json()["data"][0]["attribute_values"] is None
    assert payloads.json()["data"][0]["annotation"]["attribute_values"] is None


def test_image_list__no_attribute_values(
    db_session: Session, test_client: TestClient, mocker: MockerFixture
) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    image = create_image(session=db_session, collection_id=dataset.collection_id)
    create_annotation(
        session=db_session,
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    db_session.add(AttributeTable(dataset_id=dataset.dataset_id, name="parked"))
    db_session.commit()

    listener = mocker.Mock()
    engine = db_session.get_bind()
    sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
    try:
        response = test_client.post(
            f"/api/collections/{dataset.collection_id}/images/list", json={}
        )
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

    # The third argument of the listener is the SQL statement.
    assert not [call for call in listener.call_args_list if "attribute" in call.args[2]]
    assert response.json()["data"][0]["annotations"][0]["attribute_values"] is None
