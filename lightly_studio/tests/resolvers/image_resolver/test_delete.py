from __future__ import annotations

import uuid

from sqlmodel import Session

from lightly_studio.resolvers import image_resolver
from tests.helpers_resolvers import create_collection, create_image


def test_delete(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="a.png")
    kept_image = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="b.png"
    )

    assert image_resolver.delete(session=db_session, sample_id=image.sample_id) is True

    assert image_resolver.get_by_id(session=db_session, sample_id=image.sample_id) is None
    assert image_resolver.get_by_id(session=db_session, sample_id=kept_image.sample_id) is not None


def test_delete__unknown_sample(db_session: Session) -> None:
    assert image_resolver.delete(session=db_session, sample_id=uuid.uuid4()) is False
