"""Tests for updating the temporal span of an annotation."""

import uuid

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_helpers
from tests.resolvers.video.helpers import VideoStub, create_video


def test_update_temporal_span(db_session: Session, video_event: AnnotationBaseTable) -> None:
    annotation_id = video_event.sample_id

    annotation = annotation_resolver.update_temporal_span(
        session=db_session,
        annotation_id=annotation_id,
        start_time_s=2.5,
        end_time_s=8.0,
    )

    assert annotation.sample_id == annotation_id
    assert annotation.temporal_span_details is not None
    assert annotation.temporal_span_details.start_time_s == 2.5
    assert annotation.temporal_span_details.end_time_s == 8.0


def test_update_temporal_span__rejects_inverted_span(
    db_session: Session, video_event: AnnotationBaseTable
) -> None:
    annotation_id = video_event.sample_id

    with pytest.raises(ValueError, match=r"start_time_s must be less than end_time_s."):
        annotation_resolver.update_temporal_span(
            session=db_session,
            annotation_id=annotation_id,
            start_time_s=6.0,
            end_time_s=5.0,
        )


def test_update_temporal_span__rejects_negative_start(
    db_session: Session, video_event: AnnotationBaseTable
) -> None:
    with pytest.raises(ValueError, match=r"start_time_s must be non-negative."):
        annotation_resolver.update_temporal_span(
            session=db_session,
            annotation_id=video_event.sample_id,
            start_time_s=-0.5,
            end_time_s=5.0,
        )


def test_update_temporal_span__annotation_not_found(db_session: Session) -> None:
    annotation_id = uuid.uuid4()

    with pytest.raises(ValueError, match=f"Annotation with ID {annotation_id} not found."):
        annotation_resolver.update_temporal_span(
            session=db_session,
            annotation_id=annotation_id,
            start_time_s=1.0,
            end_time_s=2.0,
        )


def test_update_temporal_span__annotation_without_span(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    collection_id = collection.collection_id

    label = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="car"
    )
    image = create_image(
        session=db_session,
        collection_id=collection_id,
        file_path_abs="/path/to/sample.png",
    )
    annotation_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                x=10,
                y=10,
                width=20,
                height=20,
            )
        ],
    )[0]

    with pytest.raises(ValueError, match=r"does not have a temporal span"):
        annotation_resolver.update_temporal_span(
            session=db_session,
            annotation_id=annotation_id,
            start_time_s=1.0,
            end_time_s=2.0,
        )


def test_update_temporal_span__rejects_ns_span(db_session: Session) -> None:
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=fixture.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                start_time_ns=1_000,
                end_time_ns=2_000,
            )
        ],
    )[0]

    with pytest.raises(ValueError, match=r"does not have a temporal span in seconds"):
        annotation_resolver.update_temporal_span(
            session=db_session,
            annotation_id=annotation_id,
            start_time_s=1.0,
            end_time_s=2.0,
        )

    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    assert annotation.temporal_span_details is not None
    assert annotation.temporal_span_details.start_time_s is None
    assert annotation.temporal_span_details.end_time_s is None
    assert annotation.temporal_span_details.start_time_ns == 1_000
    assert annotation.temporal_span_details.end_time_ns == 2_000


def test_update_temporal_span__commit_failure_keeps_old(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(session=db_session, collection_id=collection_id, video=VideoStub())
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=video.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"start_time_s": 1.5, "end_time_s": 4.0},
    ).sample_id
    commit_mock = mocker.patch.object(
        db_session, "commit", side_effect=RuntimeError("Commit failed.")
    )

    with pytest.raises(RuntimeError, match="Commit failed"):
        annotation_resolver.update_temporal_span(
            session=db_session,
            annotation_id=annotation_id,
            start_time_s=2.5,
            end_time_s=8.0,
        )
    mocker.stop(commit_mock)

    stored = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert stored is not None
    assert stored.temporal_span_details is not None
    assert stored.temporal_span_details.start_time_s == 1.5
    assert stored.temporal_span_details.end_time_s == 4.0
