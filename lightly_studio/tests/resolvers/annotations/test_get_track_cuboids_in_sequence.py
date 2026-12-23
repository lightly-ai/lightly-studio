from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.cuboid_interpolation import CuboidInterpolationRange
from lightly_studio.resolvers import annotation_resolver, sequence_resolver
from tests.services.object_track_service import helpers


def test_get_track_cuboids_in_sequence(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10, 20, 30, 40])
    other_ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    other_track = helpers.create_track(session=db_session, scene=scene, number=2)
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=track)
    interpolated_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[1], track=track, interpolated=True
    )
    manual_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[3], track=track, px=5.0
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[4], track=track)
    # Left out: another track, another source and another sequence.
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[2], track=other_track)
    helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[2], track=track, source="predictions"
    )
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=other_ticks[1], track=track)

    result = annotation_resolver.get_track_cuboids_in_sequence(
        session=db_session,
        object_track_id=track.object_track_id,
        seq_number_range=CuboidInterpolationRange(
            sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
            annotation_source_id=_source_id(session=db_session, annotation_id=manual_id),
            start_seq_number=1,
            end_seq_number=3,
        ),
    )

    assert [
        (annotation.sample_id, cuboid.interpolated, cuboid.px, seq_number)
        for annotation, cuboid, seq_number in result
    ] == [(interpolated_id, True, 0.0, 1), (manual_id, False, 5.0, 3)]


def test_get_track_cuboids_in_sequence__same_tick(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    cuboid_ids = [
        helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[1], track=track)
        for _ in range(3)
    ]
    first_tick_id = helpers.add_cuboid(
        session=db_session, scene=scene, tick_id=ticks[0], track=track
    )

    result = annotation_resolver.get_track_cuboids_in_sequence(
        session=db_session,
        object_track_id=track.object_track_id,
        seq_number_range=CuboidInterpolationRange(
            sequence_id=_sequence_id(session=db_session, tick_id=ticks[0]),
            annotation_source_id=_source_id(session=db_session, annotation_id=first_tick_id),
            start_seq_number=0,
            end_seq_number=1,
        ),
    )

    assert [(annotation.sample_id, seq_number) for annotation, _, seq_number in result] == [
        (first_tick_id, 0),
        *((cuboid_id, 1) for cuboid_id in sorted(cuboid_ids)),
    ]


def _source_id(session: Session, annotation_id: UUID) -> UUID:
    annotation = annotation_resolver.get_by_id(session=session, annotation_id=annotation_id)
    assert annotation is not None
    return annotation.annotation_collection_id


def _sequence_id(session: Session, tick_id: UUID) -> UUID:
    return sequence_resolver.get_links_by_sample_ids(session=session, sample_ids={tick_id})[
        tick_id
    ].sequence_sample_id
