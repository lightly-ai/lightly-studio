from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import dataset_resolver
from tests.helpers_resolvers import create_collection


def test_get_by_id(db_session: Session) -> None:
    collection = create_collection(session=db_session)

    dataset = dataset_resolver.get_by_id(session=db_session, dataset_id=collection.dataset_id)

    assert dataset is not None
    assert dataset.dataset_id == collection.dataset_id


def test_get_by_id__not_found(db_session: Session) -> None:
    assert dataset_resolver.get_by_id(session=db_session, dataset_id=UUID(int=1)) is None
