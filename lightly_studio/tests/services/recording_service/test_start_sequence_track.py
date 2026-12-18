from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import (
    annotation_resolver,
    object_track_resolver,
)
from lightly_studio.services import recording_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.services.recording_service import sequence_track_helpers
from tests.write_recorder.helpers import ListRecorder


def test_start_sequence_track(db_session: Session) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )
    # The dataset already has a track 7, so the new one is numbered 8.
    object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=7, dataset_id=fixture.sequence_collection.dataset_id
            )
        ],
    )

    track = recording_service.start_sequence_track(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
        annotation_id=annotation_ids[0],
    )

    assert track is not None
    assert track.object_track_number == 8
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_ids[0])
    assert annotation is not None
    assert annotation.object_track_id == track.object_track_id
    tracks = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
    )
    assert tracks is not None
    assert [
        (view.object_track_number, [a.seq_number for a in view.annotations])
        for view in tracks.tracks
    ] == [(8, [0])]


def test_start_sequence_track__names_the_cuboid(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )

    recording_service.start_sequence_track(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
        annotation_id=annotation_ids[0],
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_TRACK
    assert action.changed_ids == {EntityType.ANNOTATION: {annotation_ids[0]}}


@pytest.mark.usefixtures("failing_recorder")
def test_start_sequence_track__failed_recorder_keeps_the_cuboid(db_session: Session) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )

    with pytest.raises(RuntimeError, match="The recorder failed"):
        recording_service.start_sequence_track(
            session=db_session,
            dataset_id=fixture.sequence_collection.dataset_id,
            sequence_id=fixture.sample_id,
            annotation_id=annotation_ids[0],
        )

    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_ids[0])
    assert annotation is not None
    assert annotation.object_track_id is not None
    assert annotation.cuboid_3d_details is not None


def test_start_sequence_track__first_track_of_dataset_is_number_one(db_session: Session) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )

    track = recording_service.start_sequence_track(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
        annotation_id=annotation_ids[0],
    )

    assert track is not None
    assert track.object_track_number == 1


def test_start_sequence_track__rejects_tracked_annotation(db_session: Session) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )
    dataset_id = fixture.sequence_collection.dataset_id
    recording_service.start_sequence_track(
        session=db_session,
        dataset_id=dataset_id,
        sequence_id=fixture.sample_id,
        annotation_id=annotation_ids[0],
    )

    with pytest.raises(ValueError, match="already belongs to a track"):
        recording_service.start_sequence_track(
            session=db_session,
            dataset_id=dataset_id,
            sequence_id=fixture.sample_id,
            annotation_id=annotation_ids[0],
        )

    tracks = object_track_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert len(tracks) == 1


def test_start_sequence_track__rejects_annotation_of_other_sequence(db_session: Session) -> None:
    fixture, _ = sequence_track_helpers.create_sequence_with_cuboids(session=db_session)
    _, other_annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )

    with pytest.raises(ValueError, match="is not on a tick of sequence"):
        recording_service.start_sequence_track(
            session=db_session,
            dataset_id=fixture.sequence_collection.dataset_id,
            sequence_id=fixture.sample_id,
            annotation_id=other_annotation_ids[0],
        )


def test_start_sequence_track__unknown_sequence(db_session: Session) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )

    result = recording_service.start_sequence_track(
        session=db_session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.group_collection.collection_id,
        annotation_id=annotation_ids[0],
    )

    assert result is None


def test_start_sequence_track__failed_attach_leaves_no_track(
    db_session: Session, mocker: MockerFixture
) -> None:
    fixture, annotation_ids = sequence_track_helpers.create_sequence_with_cuboids(
        session=db_session
    )
    dataset_id = fixture.sequence_collection.dataset_id
    mocker.patch.object(
        object_track_resolver,
        "add_annotation_to_object_track",
        side_effect=ValueError("cannot attach"),
    )

    with pytest.raises(ValueError, match="cannot attach"):
        recording_service.start_sequence_track(
            session=db_session,
            dataset_id=dataset_id,
            sequence_id=fixture.sample_id,
            annotation_id=annotation_ids[0],
        )

    tracks = object_track_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert tracks == []
