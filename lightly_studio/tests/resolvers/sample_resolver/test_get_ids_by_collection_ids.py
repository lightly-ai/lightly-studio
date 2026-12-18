from __future__ import annotations

from sqlmodel import Session

from lightly_studio.resolvers import sample_resolver
from tests.helpers_resolvers import create_collection, create_image


def test_get_ids_by_collection_ids(db_session: Session) -> None:
    first_id = create_collection(session=db_session).collection_id
    second_id = create_collection(session=db_session).collection_id
    third_id = create_collection(session=db_session).collection_id
    first_image, second_image, _ = (
        create_image(session=db_session, collection_id=collection_id)
        for collection_id in (first_id, second_id, third_id)
    )

    sample_ids = sample_resolver.get_ids_by_collection_ids(
        session=db_session, collection_ids=[first_id, second_id]
    )

    assert set(sample_ids) == {first_image.sample_id, second_image.sample_id}


def test_get_ids_by_collection_ids__no_collections(db_session: Session) -> None:
    assert sample_resolver.get_ids_by_collection_ids(session=db_session, collection_ids=[]) == []
