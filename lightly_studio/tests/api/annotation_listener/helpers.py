"""Test support for the annotation listener tests of the routes."""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers import (
    collection_resolver,
    object_track_resolver,
)
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.services.recording_service import sequence_track_helpers

CUBOID = {
    "frame_id": "odom",
    "px": 1.0,
    "py": 0.0,
    "pz": 0.5,
    "qx": 0.0,
    "qy": 0.0,
    "qz": 0.0,
    "qw": 1.0,
    "sx": 2.0,
    "sy": 1.0,
    "sz": 1.5,
}


class FakeListener:
    """Records the sample ids of each call."""

    def __init__(self) -> None:
        self.calls: list[set[UUID]] = []

    def annotations_changed(self, session: Session, sample_ids: Collection[UUID]) -> None:  # noqa: ARG002
        self.calls.append(set(sample_ids))


def create_box(session: Session) -> tuple[UUID, UUID, UUID]:
    """Creates an image collection with one boxed image. Returns the collection, image, box ids."""
    collection_id = create_collection(session=session).collection_id
    image_id, annotation_id = add_box(
        session=session, collection_id=collection_id, file_path_abs="/a.png", label_name="cat"
    )
    return collection_id, image_id, annotation_id


def add_box(
    session: Session, collection_id: UUID, file_path_abs: str, label_name: str
) -> tuple[UUID, UUID]:
    """Adds an image with one box of a new class. Returns the image and box ids."""
    image = create_image(session=session, collection_id=collection_id, file_path_abs=file_path_abs)
    label = create_annotation_label(
        session=session, root_collection_id=collection_id, label_name=label_name
    )
    annotation = create_annotation(
        session=session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    return image.sample_id, annotation.sample_id


def add_to_new_track(session: Session, collection_id: UUID, annotation_ids: list[UUID]) -> UUID:
    """Adds the annotations to a new object track. Returns the track id."""
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    assert collection is not None
    track_id = object_track_resolver.create_many(
        session=session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id)],
    )[0]
    for annotation_id in annotation_ids:
        object_track_resolver.add_annotation_to_object_track(
            session=session, annotation_id=annotation_id, object_track_id=track_id
        )
    return track_id


def track_label_id(session: Session, track_id: UUID) -> UUID:
    """Returns the annotation class of the annotations of the track."""
    return session.exec(
        select(AnnotationBaseTable.annotation_label_id).where(
            col(AnnotationBaseTable.object_track_id) == track_id
        )
    ).one()


def tick_ids(session: Session, setup: sequence_track_helpers.TrackSetup) -> list[UUID]:
    """Returns the sample ids of the ticks of the sequence, by tick number."""
    return list(
        session.exec(
            select(SampleSequenceLinkTable.sample_id)
            .where(SampleSequenceLinkTable.sequence_sample_id == setup.fixture.sample_id)
            .order_by(col(SampleSequenceLinkTable.seq_number))
        ).all()
    )
