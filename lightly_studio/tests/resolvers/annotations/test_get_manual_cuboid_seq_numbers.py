from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver, sequence_resolver
from tests.services.object_track_service import helpers


def test_get_manual_cuboid_seq_numbers(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20, 30])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    manual_id = helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[3], track=track)
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=track)
    helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[2], track=track, source="predictions"
    )

    result = annotation_resolver.get_manual_cuboid_seq_numbers(
        session=db_session,
        object_track_id=track.object_track_id,
        annotation_source_id=_source_id(session=db_session, annotation_id=manual_id),
        sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
    )

    assert result == [0, 3]


def _source_id(session: Session, annotation_id: UUID) -> UUID:
    annotation = annotation_resolver.get_by_id(session=session, annotation_id=annotation_id)
    assert annotation is not None
    return annotation.annotation_collection_id


def _sequence_id(session: Session, tick_id: UUID) -> UUID:
    return sequence_resolver.get_links_by_sample_ids(session=session, sample_ids={tick_id})[
        tick_id
    ].sequence_sample_id
