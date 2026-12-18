from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import object_track_resolver
from tests.helpers_resolvers import create_collection


def test_get_subtree_ids(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    parent_id = _create_track(session=db_session, dataset_id=dataset_id, number=1, parent_id=None)
    child_id = _create_track(
        session=db_session, dataset_id=dataset_id, number=2, parent_id=parent_id
    )
    grandchild_id = _create_track(
        session=db_session, dataset_id=dataset_id, number=3, parent_id=child_id
    )
    _create_track(session=db_session, dataset_id=dataset_id, number=4, parent_id=None)

    assert set(
        object_track_resolver.get_subtree_ids(session=db_session, object_track_id=parent_id)
    ) == {parent_id, child_id, grandchild_id}
    assert object_track_resolver.get_subtree_ids(
        session=db_session, object_track_id=grandchild_id
    ) == [grandchild_id]


def test_get_subtree_ids__missing_track(db_session: Session) -> None:
    ids = object_track_resolver.get_subtree_ids(
        session=db_session, object_track_id=UUID("00000000-0000-0000-0000-000000000001")
    )

    assert ids == []


def _create_track(session: Session, dataset_id: UUID, number: int, parent_id: UUID | None) -> UUID:
    [track_id] = object_track_resolver.create_many(
        session=session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=number,
                dataset_id=dataset_id,
                parent_object_track_id=parent_id,
            )
        ],
    )
    return track_id
