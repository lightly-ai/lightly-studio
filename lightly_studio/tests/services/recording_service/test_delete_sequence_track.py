from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from lightly_studio.services import recording_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.services.recording_service import sequence_track_helpers
from tests.services.recording_service.sequence_track_helpers import TrackSetup
from tests.write_recorder.helpers import ListRecorder


def test_delete_sequence_track(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=5, covered=[1, 2, 3])
    annotation_ids = [
        a.annotation_id
        for a in sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    ]

    deleted = _delete(session=db_session, setup=setup)

    assert deleted == 3
    for annotation_id in annotation_ids:
        assert (
            annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id) is None
        )
    tracks = recording_service.get_sequence_tracks(
        session=db_session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.sample_id,
    )
    assert tracks is not None
    assert tracks.tracks == []
    remaining = object_track_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=setup.fixture.sequence_collection.dataset_id
    )
    assert setup.track_id not in [track.object_track_id for track in remaining]


def test_delete_sequence_track__names_the_deleted_cuboids(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=5, covered=[1, 2])
    annotation_ids = {
        annotation.annotation_id
        for annotation in sequence_track_helpers.track_annotations(session=db_session, setup=setup)
    }

    _delete(session=db_session, setup=setup)

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_DELETE
    assert action.changed_ids == {EntityType.ANNOTATION: annotation_ids}


def test_delete_sequence_track__keeps_other_tracks(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    other = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])

    _delete(session=db_session, setup=setup)

    assert len(sequence_track_helpers.track_annotations(session=db_session, setup=other)) == 2


def test_delete_sequence_track__keeps_parent_with_child_track(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1, 2])
    child_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=2,
                dataset_id=setup.fixture.sequence_collection.dataset_id,
                parent_object_track_id=setup.track_id,
            )
        ],
    )[0]
    child_annotation = sequence_track_helpers.track_annotations(session=db_session, setup=setup)[2]
    object_track_resolver.add_annotation_to_object_track(
        session=db_session,
        annotation_id=child_annotation.annotation_id,
        object_track_id=child_id,
    )

    assert _delete(session=db_session, setup=setup) == 2
    assert (
        annotation_resolver.get_all_by_object_track_id(
            session=db_session, object_track_id=setup.track_id
        )
        == []
    )

    remaining = object_track_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=setup.fixture.sequence_collection.dataset_id
    )
    assert {track.object_track_id for track in remaining} == {setup.track_id, child_id}
    child = next(track for track in remaining if track.object_track_id == child_id)
    assert child.parent_object_track_id == setup.track_id
    assert (
        annotation_resolver.get_by_id(
            session=db_session, annotation_id=child_annotation.annotation_id
        )
        is not None
    )


def test_delete_sequence_track__retry_is_rejected(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[1])
    _delete(session=db_session, setup=setup)

    with pytest.raises(ValueError, match="no annotations from this source"):
        _delete(session=db_session, setup=setup)


def test_delete_sequence_track__unknown_sequence(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[1])

    result = recording_service.delete_sequence_track(
        session=db_session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.group_collection.collection_id,
        track_id=setup.track_id,
        annotation_source_id=setup.source_id,
    )

    assert result is None


def _delete(session: Session, setup: TrackSetup) -> int | None:
    return recording_service.delete_sequence_track(
        session=session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.sample_id,
        track_id=setup.track_id,
        annotation_source_id=setup.source_id,
    )
