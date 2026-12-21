"""Tests for temporal span validation when creating annotations."""

from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers as mcap_helpers
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames

START_TIME_NS = 1_700_000_000_000_000_001
END_TIME_NS = 1_700_000_000_500_000_000


@pytest.mark.parametrize(
    ("start_time_s", "end_time_s", "error_match"),
    [
        (1.0, None, "Missing start_time_s or end_time_s"),
        (None, 2.0, "Missing start_time_s or end_time_s"),
        (-1.0, 2.0, "start_time_s must be non-negative"),
        (3.0, 2.0, "start_time_s must be less than end_time_s"),
    ],
)
def test_create_many__invalid_temporal_span(
    db_session: Session,
    start_time_s: float | None,
    end_time_s: float | None,
    error_match: str,
) -> None:
    """Invalid temporal span input is rejected."""
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=db_session, collection_id=collection.collection_id, video=VideoStub()
    )
    label = create_annotation_label(
        session=db_session,
        root_collection_id=collection.collection_id,
        label_name="classification",
    )

    with pytest.raises(ValueError, match=error_match):
        annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection.collection_id,
            annotations=[
                AnnotationCreate(
                    parent_sample_id=video.sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    start_time_s=start_time_s,
                    end_time_s=end_time_s,
                )
            ],
        )


def test_create_many__rejects_frame_span_even_with_video_collection(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(duration_s=1, fps=1),
    )
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    event = AnnotationCreate(
        parent_sample_id=video.video_sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        start_time_s=0,
        end_time_s=1,
    )
    frame_event = event.model_copy(update={"parent_sample_id": video.frame_sample_ids[0]})
    with pytest.raises(ValueError, match="require a video or MCAP sequence parent"):
        annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection.collection_id,
            annotations=[event, frame_event],
        )
    assert all(child.sample_type != SampleType.ANNOTATION for child in collection.children)


def test_create_many__mcap_sequence_parent_with_ns_span(db_session: Session) -> None:
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)

    annotation_ids = annotation_resolver.create_many(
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
    )

    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_ids[0])
    assert annotation is not None
    span = annotation.temporal_span_details
    assert span is not None
    assert span.start_time_ns == START_TIME_NS
    assert span.end_time_ns == END_TIME_NS
    assert span.start_time_s is None
    assert span.end_time_s is None


def test_create_many__mcap_sequence_rejects_seconds_span(db_session: Session) -> None:
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)

    with pytest.raises(ValueError, match="require a video or MCAP sequence parent"):
        annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection_id,
            annotations=[
                AnnotationCreate(
                    parent_sample_id=fixture.sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    start_time_s=0.0,
                    end_time_s=1.0,
                )
            ],
        )


def test_create_many__rejects_seconds_and_ns_span(db_session: Session) -> None:
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)

    with pytest.raises(ValueError, match="require a video or MCAP sequence parent"):
        annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection_id,
            annotations=[
                AnnotationCreate(
                    parent_sample_id=fixture.sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    start_time_s=0.0,
                    end_time_s=1.0,
                    start_time_ns=START_TIME_NS,
                    end_time_ns=END_TIME_NS,
                )
            ],
        )


def test_create_many__video_rejects_ns_span(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=db_session, collection_id=collection.collection_id, video=VideoStub()
    )
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)

    with pytest.raises(ValueError, match="require a video or MCAP sequence parent"):
        annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection.collection_id,
            annotations=[
                AnnotationCreate(
                    parent_sample_id=video.sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    start_time_ns=START_TIME_NS,
                    end_time_ns=END_TIME_NS,
                )
            ],
        )


@pytest.mark.parametrize(
    ("start_time_ns", "end_time_ns", "error_match"),
    [
        (5_000, 5_000, "start_time_ns must be less than end_time_ns"),
        (5_000, 4_000, "start_time_ns must be less than end_time_ns"),
        (-1, 4_000, "start_time_ns must be non-negative"),
        (5_000, 2**63, "end_time_ns must be at most 9223372036854775807"),
    ],
)
def test_create_many__invalid_ns_span(
    db_session: Session, start_time_ns: int, end_time_ns: int, error_match: str
) -> None:
    fixture = mcap_helpers.create_mcap_sequence(session=db_session)
    collection_id = fixture.sequence_collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)

    with pytest.raises(ValueError, match=error_match):
        annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection_id,
            annotations=[
                AnnotationCreate(
                    parent_sample_id=fixture.sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    start_time_ns=start_time_ns,
                    end_time_ns=end_time_ns,
                )
            ],
        )


def test_create_many__ns_span_on_image_parent(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)

    with pytest.raises(
        ValueError,
        match=r"Temporal annotations require a video or MCAP sequence parent in the specified "
        r"collection\.",
    ):
        annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection.collection_id,
            annotations=[
                AnnotationCreate(
                    parent_sample_id=image.sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                    start_time_ns=START_TIME_NS,
                    end_time_ns=END_TIME_NS,
                )
            ],
        )
