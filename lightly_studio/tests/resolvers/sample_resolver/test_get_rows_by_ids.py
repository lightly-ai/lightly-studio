from __future__ import annotations

import uuid

import pytest
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.image import ImageTable
from lightly_studio.resolvers import sample_resolver
from tests.helpers_resolvers import create_collection, create_image


def test_get_rows_by_ids(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")

    rows = sample_resolver.get_rows_by_ids(
        session=db_session,
        sample_type=SampleType.IMAGE,
        sample_ids=[image_b.sample_id, uuid.uuid4(), image_a.sample_id, image_b.sample_id],
    )

    assert all(isinstance(row, ImageTable) for row in rows)
    assert [row.sample_id for row in rows] == [
        image_b.sample_id,
        image_a.sample_id,
        image_b.sample_id,
    ]


def test_get_rows_by_ids__other_sample_type(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)

    rows = sample_resolver.get_rows_by_ids(
        session=db_session, sample_type=SampleType.VIDEO, sample_ids=[image.sample_id]
    )

    assert rows == []


def test_get_rows_by_ids__sample_type_without_rows(db_session: Session) -> None:
    with pytest.raises(ValueError, match="Samples of type 'caption' have no rows"):
        sample_resolver.get_rows_by_ids(
            session=db_session, sample_type=SampleType.CAPTION, sample_ids=[]
        )
