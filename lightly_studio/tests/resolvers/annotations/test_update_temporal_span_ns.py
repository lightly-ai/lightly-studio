"""Tests for updating the nanosecond temporal span of an annotation."""

from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import create_annotation_label, create_collection
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_helpers
from tests.resolvers.video.helpers import VideoStub, create_video

START_TIME_NS = 1_000
END_TIME_NS = 2_000


def _create_ns_classification(db_session: Session) -> UUID:
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    return annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=fixture.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                start_time_ns=START_TIME_NS,
                end_time_ns=END_TIME_NS,
            )
        ],
    )[0]


def test_update_temporal_span_ns(db_session: Session) -> None:
    annotation_id = _create_ns_classification(db_session)

    annotation = annotation_resolver.update_temporal_span_ns(
        session=db_session,
        annotation_id=annotation_id,
        start_time_ns=3_000,
        end_time_ns=9_000,
    )

    assert annotation.sample_id == annotation_id
    assert annotation.temporal_span_details is not None
    assert annotation.temporal_span_details.start_time_ns == 3_000
    assert annotation.temporal_span_details.end_time_ns == 9_000
    assert annotation.temporal_span_details.start_time_s is None
    assert annotation.temporal_span_details.end_time_s is None


@pytest.mark.parametrize(
    ("start_time_ns", "end_time_ns", "error_match"),
    [
        (5_000, 5_000, "start_time_ns must be less than end_time_ns"),
        (5_000, 4_000, "start_time_ns must be less than end_time_ns"),
        (-1, 4_000, "start_time_ns must be non-negative"),
        (5_000, 2**63, "end_time_ns must be at most 9223372036854775807"),
    ],
)
def test_update_temporal_span_ns__invalid_span(
    db_session: Session, start_time_ns: int, end_time_ns: int, error_match: str
) -> None:
    annotation_id = _create_ns_classification(db_session)

    with pytest.raises(ValueError, match=error_match):
        annotation_resolver.update_temporal_span_ns(
            session=db_session,
            annotation_id=annotation_id,
            start_time_ns=start_time_ns,
            end_time_ns=end_time_ns,
        )

    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    assert annotation.temporal_span_details is not None
    assert annotation.temporal_span_details.start_time_ns == START_TIME_NS
    assert annotation.temporal_span_details.end_time_ns == END_TIME_NS


def test_update_temporal_span_ns__commit_failure_keeps_old(
    db_session: Session, mocker: MockerFixture
) -> None:
    annotation_id = _create_ns_classification(db_session)
    commit_mock = mocker.patch.object(
        db_session, "commit", side_effect=RuntimeError("Commit failed.")
    )

    with pytest.raises(RuntimeError, match="Commit failed"):
        annotation_resolver.update_temporal_span_ns(
            session=db_session,
            annotation_id=annotation_id,
            start_time_ns=3_000,
            end_time_ns=9_000,
        )
    mocker.stop(commit_mock)

    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    assert annotation.temporal_span_details is not None
    assert annotation.temporal_span_details.start_time_ns == START_TIME_NS
    assert annotation.temporal_span_details.end_time_ns == END_TIME_NS


def test_update_temporal_span_ns__annotation_not_found(db_session: Session) -> None:
    with pytest.raises(ValueError, match=r"not found"):
        annotation_resolver.update_temporal_span_ns(
            session=db_session,
            annotation_id=uuid4(),
            start_time_ns=1,
            end_time_ns=2,
        )


def test_update_temporal_span_ns__rejects_seconds_span(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=db_session, collection_id=collection.collection_id, video=VideoStub()
    )
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    annotation_id = annotation_resolver.create_many(
        session=db_session,
        parent_collection_id=collection.collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=video.sample_id,
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.CLASSIFICATION,
                start_time_s=1.0,
                end_time_s=2.0,
            )
        ],
    )[0]

    with pytest.raises(ValueError, match=r"does not have a nanosecond temporal span"):
        annotation_resolver.update_temporal_span_ns(
            session=db_session,
            annotation_id=annotation_id,
            start_time_ns=1,
            end_time_ns=2,
        )

    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    assert annotation.temporal_span_details is not None
    assert annotation.temporal_span_details.start_time_s == 1.0
    assert annotation.temporal_span_details.start_time_ns is None
