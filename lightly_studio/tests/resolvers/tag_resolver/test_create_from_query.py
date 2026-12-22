from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from lightly_studio.models.sample import SampleTable
from lightly_studio.models.tag import TagCreate
from lightly_studio.resolvers import tag_resolver
from tests.helpers_resolvers import create_collection, create_image, create_tag


def test_create_from_query(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")

    tag = tag_resolver.create_from_query(
        session=db_session,
        tag=TagCreate(name="new", collection_id=collection_id),
        sample_ids_query=select(SampleTable.sample_id).where(
            col(SampleTable.sample_id) == image.sample_id
        ),
    )

    assert tag.name == "new"
    assert tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=tag.tag_id) == [
        image.sample_id
    ]


def test_create_from_query__name_conflict(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    existing_tag = create_tag(session=db_session, collection_id=collection_id, tag_name="taken")

    with pytest.raises(IntegrityError):
        tag_resolver.create_from_query(
            session=db_session,
            tag=TagCreate(name="taken", collection_id=collection_id),
            sample_ids_query=select(SampleTable.sample_id),
        )

    assert (
        tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=existing_tag.tag_id) == []
    )


def test_create_from_query__no_samples(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id

    with pytest.raises(ValueError, match=r"^No samples match"):
        tag_resolver.create_from_query(
            session=db_session,
            tag=TagCreate(name="new", collection_id=collection_id),
            sample_ids_query=select(SampleTable.sample_id),
        )

    assert (
        tag_resolver.get_by_name(session=db_session, tag_name="new", collection_id=collection_id)
        is None
    )
