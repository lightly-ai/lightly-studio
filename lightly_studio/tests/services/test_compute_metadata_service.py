from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.errors import TagNotFoundError
from lightly_studio.services import compute_metadata_service
from tests.helpers_resolvers import create_collection, create_tag


def test_get_query_tag_id(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    query_tag = create_tag(session=db_session, collection_id=collection_id, tag_name="query")

    query_tag_id = compute_metadata_service.get_query_tag_id(
        session=db_session, collection_id=collection_id, query_tag_name="query"
    )

    assert query_tag_id == query_tag.tag_id


def test_get_query_tag_id__unknown_tag(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_tag(session=db_session, collection_id=collection_id, tag_name="query")

    with pytest.raises(TagNotFoundError, match=r"^Query tag not found$"):
        compute_metadata_service.get_query_tag_id(
            session=db_session, collection_id=collection_id, query_tag_name="other"
        )
