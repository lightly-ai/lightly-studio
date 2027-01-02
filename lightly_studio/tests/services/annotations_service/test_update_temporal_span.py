"""Tests for updating the temporal span of an annotation."""

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.services import annotations_service
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import create_annotation, create_annotation_label, create_collection
from tests.resolvers.video.helpers import VideoStub, create_video
from tests.write_recorder.helpers import ListRecorder


def test_update_temporal_span(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(session=db_session, collection_id=collection_id, video=VideoStub())
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    video_event = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=video.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"start_time_s": 1.5, "end_time_s": 4.0},
    )

    annotation = annotations_service.update_temporal_span(
        session=db_session,
        annotation_id=video_event.sample_id,
        start_time_s=2.5,
        end_time_s=8.0,
    )

    assert annotation.sample_id == video_event.sample_id
    assert annotation.temporal_span_details is not None
    assert annotation.temporal_span_details.start_time_s == 2.5
    assert annotation.temporal_span_details.end_time_s == 8.0


def test_update_temporal_span__records_update(
    db_session: Session, list_recorder: ListRecorder
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(session=db_session, collection_id=collection_id, video=VideoStub())
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    video_event_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=video.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"start_time_s": 1.5, "end_time_s": 4.0},
    ).sample_id

    annotations_service.update_temporal_span(
        session=db_session, annotation_id=video_event_id, start_time_s=2.5, end_time_s=8.0
    )

    [action] = list_recorder.actions
    assert action.action_type == ActionType.ANNOTATION_UPDATE_TEMPORAL_SPAN
    assert action.changed_ids == {EntityType.ANNOTATION: {video_event_id}}
