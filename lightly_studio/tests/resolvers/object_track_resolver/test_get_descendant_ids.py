from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import object_track_resolver
from tests.helpers_resolvers import create_collection


def test_get_descendant_ids(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    root_id, other_root_id = _create_tracks(
        session=db_session, dataset_id=dataset_id, numbers=[1, 2], parent_id=None
    )
    child_id, other_child_id = _create_tracks(
        session=db_session, dataset_id=dataset_id, numbers=[3, 4], parent_id=root_id
    )
    (grandchild_id,) = _create_tracks(
        session=db_session, dataset_id=dataset_id, numbers=[5], parent_id=child_id
    )
    _create_tracks(session=db_session, dataset_id=dataset_id, numbers=[6], parent_id=other_root_id)

    descendant_ids = object_track_resolver.get_descendant_ids(
        session=db_session, object_track_id=root_id
    )

    assert descendant_ids == {child_id, other_child_id, grandchild_id}


def test_get_descendant_ids__no_children(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    (track_id,) = _create_tracks(
        session=db_session, dataset_id=dataset_id, numbers=[1], parent_id=None
    )

    descendant_ids = object_track_resolver.get_descendant_ids(
        session=db_session, object_track_id=track_id
    )

    assert descendant_ids == set()


def _create_tracks(
    session: Session, dataset_id: UUID, numbers: list[int], parent_id: UUID | None
) -> list[UUID]:
    return object_track_resolver.create_many(
        session=session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=number,
                dataset_id=dataset_id,
                parent_object_track_id=parent_id,
            )
            for number in numbers
        ],
    )
