"""Builds MCAP sequences with cuboids, with or without an object track."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.mcap_sequence_tracks import TrackAnnotationView
from lightly_studio.models.sequence import SampleSequenceLinkTable
from lightly_studio.resolvers import annotation_resolver, group_resolver, object_track_resolver
from lightly_studio.services import recording_service
from tests.helpers_resolvers import create_annotation_label, cuboid_create
from tests.resolvers.mcap_group_sequence_resolver import helpers
from tests.resolvers.mcap_group_sequence_resolver.helpers import McapSequenceFixture


@dataclass
class TrackSetup:
    """An MCAP sequence with one object track.

    Attributes:
        fixture: The sequence and its collections.
        track_id: The ID of the object track.
        source_id: The ID of the annotation source of the track annotations.
    """

    fixture: McapSequenceFixture
    track_id: UUID
    source_id: UUID


def create_track(
    session: Session, tick_count: int, covered: Sequence[int], px: float = 1.0
) -> TrackSetup:
    """Creates a sequence whose track holds a drawn cuboid at x=`px` on each `covered` tick."""
    fixture = helpers.create_mcap_sequence(session=session)
    group_ids = group_resolver.create_many(
        session=session,
        collection_id=fixture.group_collection.collection_id,
        groups=[set() for _ in range(tick_count)],
    )
    for seq_number, group_id in enumerate(group_ids):
        session.add(
            SampleSequenceLinkTable(
                sample_id=group_id,
                sequence_sample_id=fixture.sample_id,
                seq_number=seq_number,
                timestamp_ns=1_000 + seq_number,
            )
        )
    label = create_annotation_label(
        session=session,
        root_collection_id=fixture.group_collection.collection_id,
        label_name="truck",
    )
    track_id = object_track_resolver.create_many(
        session=session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=1, dataset_id=fixture.sequence_collection.dataset_id
            )
        ],
    )[0]
    annotation_resolver.create_many(
        session=session,
        parent_collection_id=fixture.group_collection.collection_id,
        annotations=[
            cuboid_create(
                parent_sample_id=group_ids[seq_number],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
                px=px,
            )
            for seq_number in covered
        ],
        collection_name="ground_truth",
    )
    session.commit()
    tracks = recording_service.get_sequence_tracks(
        session=session,
        dataset_id=fixture.sequence_collection.dataset_id,
        sequence_id=fixture.sample_id,
    )
    assert tracks is not None
    return TrackSetup(
        fixture=fixture,
        track_id=track_id,
        source_id=tracks.tracks[-1].annotation_source_id,
    )


def create_sequence_with_cuboids(session: Session) -> tuple[McapSequenceFixture, list[UUID]]:
    """Creates a two tick sequence with one untracked cuboid per tick."""
    fixture = helpers.create_mcap_sequence(session=session)
    group_ids = group_resolver.create_many(
        session=session,
        collection_id=fixture.group_collection.collection_id,
        groups=[set(), set()],
    )
    for seq_number, group_id in enumerate(group_ids):
        session.add(
            SampleSequenceLinkTable(
                sample_id=group_id,
                sequence_sample_id=fixture.sample_id,
                seq_number=seq_number,
                timestamp_ns=1_000 + seq_number,
            )
        )
    label = create_annotation_label(
        session=session,
        root_collection_id=fixture.group_collection.collection_id,
        label_name="truck",
    )
    annotation_ids = annotation_resolver.create_many(
        session=session,
        parent_collection_id=fixture.group_collection.collection_id,
        annotations=[
            cuboid_create(parent_sample_id=group_id, annotation_label_id=label.annotation_label_id)
            for group_id in group_ids
        ],
        collection_name="ground_truth",
    )
    session.commit()
    return fixture, annotation_ids


def track_annotations(session: Session, setup: TrackSetup) -> list[TrackAnnotationView]:
    result = recording_service.get_sequence_tracks(
        session=session,
        dataset_id=setup.fixture.sequence_collection.dataset_id,
        sequence_id=setup.fixture.sample_id,
    )
    assert result is not None
    (track,) = [t for t in result.tracks if t.object_track_id == setup.track_id]
    return track.annotations
