"""Tests for the get_parent_sample_ids_by_object_track_id resolver."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)
from tests.services.recording_service import sequence_track_helpers


def test_get_parent_sample_ids_by_object_track_id(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    image_c = create_image(session=db_session, collection_id=collection_id, file_path_abs="/c.png")
    track_id, other_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=2, dataset_id=collection.dataset_id),
        ],
    )
    create_annotations(
        session=db_session,
        collection_id=collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image_a.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=image_b.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=image_c.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=other_track_id,
            ),
        ],
    )

    parent_sample_ids = annotation_resolver.get_parent_sample_ids_by_object_track_id(
        session=db_session, object_track_id=track_id
    )

    assert parent_sample_ids == {image_a.sample_id, image_b.sample_id}


def test_get_parent_sample_ids_by_object_track_id__annotation_collection(
    db_session: Session,
) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    tick_ids = _tick_ids(session=db_session, sequence_id=setup.fixture.sample_id)

    in_source = annotation_resolver.get_parent_sample_ids_by_object_track_id(
        session=db_session, object_track_id=setup.track_id, annotation_collection_id=setup.source_id
    )
    in_other_source = annotation_resolver.get_parent_sample_ids_by_object_track_id(
        session=db_session, object_track_id=setup.track_id, annotation_collection_id=uuid4()
    )

    assert in_source == {tick_ids[0], tick_ids[1]}
    assert in_other_source == set()


def test_get_parent_sample_ids_by_object_track_id__sequence(db_session: Session) -> None:
    setup = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    tick_ids = _tick_ids(session=db_session, sequence_id=setup.fixture.sample_id)

    in_sequence = annotation_resolver.get_parent_sample_ids_by_object_track_id(
        session=db_session, object_track_id=setup.track_id, sequence_id=setup.fixture.sample_id
    )
    in_other_sequence = annotation_resolver.get_parent_sample_ids_by_object_track_id(
        session=db_session, object_track_id=setup.track_id, sequence_id=uuid4()
    )

    assert in_sequence == {tick_ids[0], tick_ids[1]}
    assert in_other_sequence == set()


def _tick_ids(session: Session, sequence_id: UUID) -> list[UUID]:
    """Returns the sample ids of the ticks of the sequence, by tick number."""
    return list(
        session.exec(
            select(SampleSequenceLinkTable.sample_id)
            .where(SampleSequenceLinkTable.sequence_sample_id == sequence_id)
            .order_by(col(SampleSequenceLinkTable.seq_number))
        ).all()
    )
