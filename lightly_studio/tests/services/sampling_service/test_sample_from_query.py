from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import image_resolver, tag_resolver
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from lightly_studio.sampling.sampling_config import EmbeddingDiversityStrategy, SamplingConfig
from lightly_studio.services import sampling_service
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_samples_with_embeddings,
)


def test_sample_from_query(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    embedding_model = create_embedding_model(
        session=db_session, collection_id=collection_id, set_as_default=True
    )
    images = create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=[
            (ImageStub(path="a.jpg", width=10), [1.0, 0.0]),
            (ImageStub(path="b.jpg", width=20), [0.0, 1.0]),
        ],
    )
    narrow = IntegerExpr(
        field=FieldRef(table="image", name="width"),
        operator=OrdinalComparisonOperator.LT,
        value=15,
    )

    sampling_service.sample_from_query(
        session=db_session,
        config=_config(collection_id=collection_id),
        request=SampleQueryRequest(query_expr=QueryExpr(match_expr=narrow)),
        limit=None,
    )

    tag = tag_resolver.get_by_name(
        session=db_session, tag_name="selected", collection_id=collection_id
    )
    assert tag is not None
    selected_ids = image_resolver.get_sample_ids(
        session=db_session,
        collection_id=collection_id,
        filters=ImageFilter(sample_filter=SampleFilter(tag_ids=[tag.tag_id])),
    )
    assert selected_ids == {images[0].sample_id}


def test_sample_from_query__annotation_collection(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id

    with pytest.raises(
        ValueError, match=r"is not an image, video, video frame or group collection"
    ):
        sampling_service.sample_from_query(
            session=db_session,
            config=_config(collection_id=collection_id),
            request=SampleQueryRequest(),
            limit=None,
        )


def test_sample_from_query__unknown_collection(db_session: Session) -> None:
    with pytest.raises(
        ValueError, match=r"is not an image, video, video frame or group collection"
    ):
        sampling_service.sample_from_query(
            session=db_session,
            config=_config(collection_id=uuid4()),
            request=SampleQueryRequest(),
            limit=None,
        )


def _config(collection_id: UUID) -> SamplingConfig:
    return SamplingConfig(
        collection_id=collection_id,
        n_samples_to_select=1,
        sampling_result_tag_name="selected",
        strategies=[EmbeddingDiversityStrategy()],
    )
