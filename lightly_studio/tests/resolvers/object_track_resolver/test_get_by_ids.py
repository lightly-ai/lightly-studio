from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import object_track_resolver
from tests.helpers_resolvers import create_collection

MISSING_ID = UUID("00000000-0000-0000-0000-000000000001")


def test_get_by_ids(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    first_id, second_id, _ = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=number, dataset_id=dataset_id)
            for number in [1, 2, 3]
        ],
    )

    tracks = object_track_resolver.get_by_ids(
        session=db_session, object_track_ids=[first_id, second_id, MISSING_ID]
    )

    assert sorted(track.object_track_number for track in tracks) == [1, 2]
