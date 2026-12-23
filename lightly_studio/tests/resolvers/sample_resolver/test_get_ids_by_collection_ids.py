from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.resolvers import sample_resolver
from lightly_studio.utils import batching
from tests.helpers_resolvers import create_collection, create_image


@pytest.mark.parametrize(
    ("batch_size", "expected_queries"), [(batching.DEFAULT_BATCH_SIZE, 1), (1, 2)]
)
def test_get_ids_by_collection_ids(
    db_session: Session, mocker: MockerFixture, batch_size: int, expected_queries: int
) -> None:
    first_id = create_collection(session=db_session).collection_id
    second_id = create_collection(session=db_session).collection_id
    third_id = create_collection(session=db_session).collection_id
    first_image, second_image, _ = (
        create_image(session=db_session, collection_id=collection_id)
        for collection_id in (first_id, second_id, third_id)
    )

    batched = batching.batched
    mocker.patch.object(
        batching, "batched", side_effect=lambda items: batched(items=items, batch_size=batch_size)
    )

    exec_spy = mocker.spy(db_session, "exec")

    sample_ids = sample_resolver.get_ids_by_collection_ids(
        session=db_session, collection_ids=[first_id, second_id]
    )

    assert sorted(sample_ids) == sorted([first_image.sample_id, second_image.sample_id])
    assert exec_spy.call_count == expected_queries


def test_get_ids_by_collection_ids__no_collections(db_session: Session) -> None:
    assert sample_resolver.get_ids_by_collection_ids(session=db_session, collection_ids=[]) == []
