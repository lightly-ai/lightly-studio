"""Helpers to build a track whose dimensions are applied or restored."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.models.mcap_sequence_tracks import TrackDimensionsView
from lightly_studio.resolvers import sequence_resolver
from lightly_studio.services import recording_service
from tests.services.object_track_service import helpers

SECOND_NS = 1_000_000_000
SOURCE_SIZE = (6.0, 2.0, 2.0)
OLD_SIZE = (4.0, 2.0, 1.5)


@dataclass
class TrackSetup:
    scene: helpers.Scene
    ticks: list[UUID]
    track: ObjectTrackTable
    sequence_id: UUID
    source_id: UUID
    annotation_ids: dict[int, UUID]


def create_track(session: Session) -> TrackSetup:
    """Ticks 0 and 2 are manual, tick 1 is interpolated, tick 3 is empty, tick 4 is manual.

    The cuboid of tick 4 has `SOURCE_SIZE`, the others `OLD_SIZE`. All centers are the origin.
    """
    scene = helpers.create_scene(session=session)
    ticks = helpers.add_sequence(
        session=session, scene=scene, timestamps=[second * SECOND_NS for second in range(5)]
    )
    track = helpers.create_track(session=session, scene=scene, number=1)
    annotation_ids = {}
    for seq_number, interpolated, size in (
        (0, False, OLD_SIZE),
        (1, True, OLD_SIZE),
        (2, False, OLD_SIZE),
        (4, False, SOURCE_SIZE),
    ):
        annotation_ids[seq_number] = helpers.add_cuboid(
            session=session,
            scene=scene,
            tick_id=ticks[seq_number],
            track=track,
            interpolated=interpolated,
            size=size,
        )
    links = sequence_resolver.get_links_by_sample_ids(session=session, sample_ids={ticks[0]})
    first = helpers.cuboids_by_tick(session=session, track=track)[ticks[0]][0]
    return TrackSetup(
        scene=scene,
        ticks=ticks,
        track=track,
        sequence_id=links[ticks[0]].sequence_sample_id,
        source_id=first.annotation_collection_id,
        annotation_ids=annotation_ids,
    )


def apply(
    session: Session,
    setup: TrackSetup,
    source_seq_number: int = 4,
) -> TrackDimensionsView | None:
    return recording_service.apply_track_dimensions(
        session=session,
        dataset_id=setup.scene.dataset_id,
        sequence_id=setup.sequence_id,
        track_id=setup.track.object_track_id,
        source_annotation_id=setup.annotation_ids[source_seq_number],
        annotation_source_id=setup.source_id,
    )


def cuboids_by_seq_number(
    session: Session, setup: TrackSetup
) -> dict[int, tuple[AnnotationBaseTable, Cuboid3DAnnotationTable]]:
    """Return the track's cuboid of each tick, in `setup.sequence_id` and source."""
    by_tick = helpers.cuboids_by_tick(session=session, track=setup.track)
    result = {}
    for seq_number, tick_id in enumerate(setup.ticks):
        for annotation in by_tick.get(tick_id, []):
            if annotation.annotation_collection_id != setup.source_id:
                continue
            assert annotation.cuboid_3d_details is not None
            result[seq_number] = (annotation, annotation.cuboid_3d_details)
    return result
