from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlmodel import Session, col, select

from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.services.sample_services import dataset_query_service
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery
from tests.helpers_resolvers import create_collection, create_image


def test_get_samples__unsupported_sample_type(db_session: Session) -> None:
    with pytest.raises(NotImplementedError, match="No SQL query for sample type"):
        dataset_query_service.get_samples(
            session=db_session,
            collection_id=uuid4(),
            sample_type=SampleType.SEQUENCE,
            query=SqlSampleQuery(),
        )


def test_get_images(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    # The insertion order is the reverse of the default order, which is by creation time.
    for width, day in ((10, 4), (20, 3), (30, 2), (40, 1)):
        image = create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=f"{width}.png",
            width=width,
        )
        image.created_at = datetime(2024, 1, day, tzinfo=timezone.utc)
    db_session.commit()

    query = SqlSampleQuery(match_expression=ImageSampleField.width > 10, offset=1, limit=2)
    images = dataset_query_service.get_images(
        session=db_session, collection_id=collection_id, query=query
    )

    assert [image.file_path_abs for image in images] == ["30.png", "20.png"]


def test_get_images__sample_ids(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=collection_id, file_path_abs="a.png")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="b.png")
    other_id = create_collection(session=db_session).collection_id
    create_image(session=db_session, collection_id=other_id, file_path_abs="c.png")

    sample_ids = select(SampleTable.sample_id).where(
        col(SampleTable.sample_id) != image_b.sample_id
    )
    images = dataset_query_service.get_images(
        session=db_session, collection_id=collection_id, query=SqlSampleQuery(sample_ids=sample_ids)
    )

    assert [image.file_path_abs for image in images] == ["a.png"]
