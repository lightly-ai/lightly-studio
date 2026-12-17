from __future__ import annotations

from sqlmodel import Session

from lightly_studio.resolvers import mcap_sequence_track_resolver, sequence_resolver
from tests.services.object_track_service import helpers


def test_get_all__one_track(db_session: Session) -> None:
    scene = helpers.create_scene(session=db_session)
    ticks = helpers.add_sequence(session=db_session, scene=scene, timestamps=[0, 10])
    track = helpers.create_track(session=db_session, scene=scene, number=1)
    other_track = helpers.create_track(session=db_session, scene=scene, number=2)
    annotation_ids = [
        helpers.add_cuboid(session=db_session, scene=scene, tick_id=tick_id, track=track)
        for tick_id in ticks
    ]
    helpers.add_cuboid(session=db_session, scene=scene, tick_id=ticks[0], track=other_track)
    sequence_id = sequence_resolver.get_links_by_sample_ids(
        session=db_session, sample_ids={ticks[0]}
    )[ticks[0]].sequence_sample_id

    result = mcap_sequence_track_resolver.get_all(
        session=db_session,
        dataset_id=scene.dataset_id,
        sequence_id=sequence_id,
        object_track_id=track.object_track_id,
    )

    assert [view.object_track_id for view in result.tracks] == [track.object_track_id]
    assert [
        (annotation.seq_number, annotation.annotation_id)
        for annotation in result.tracks[0].annotations
    ] == [(0, annotation_ids[0]), (1, annotation_ids[1])]
