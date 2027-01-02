from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import collection_resolver
from tests.helpers_resolvers import create_collection


def test_get_dataset_ids_by_ids(db_session: Session) -> None:
    first = create_collection(session=db_session, collection_name="first")
    first_child = create_collection(
        session=db_session,
        collection_name="child",
        parent_collection_id=first.collection_id,
    )
    second = create_collection(session=db_session, collection_name="second")
    create_collection(session=db_session, collection_name="third")

    assert collection_resolver.get_dataset_ids_by_ids(
        session=db_session,
        collection_ids=[first.collection_id, first_child.collection_id, second.collection_id],
    ) == {first.dataset_id, second.dataset_id}


def test_get_dataset_ids_by_ids__missing_id(db_session: Session) -> None:
    assert (
        collection_resolver.get_dataset_ids_by_ids(session=db_session, collection_ids=[UUID(int=1)])
        == set()
    )


def test_get_dataset_ids_by_ids__empty_input(db_session: Session) -> None:
    assert (
        collection_resolver.get_dataset_ids_by_ids(session=db_session, collection_ids=[]) == set()
    )
