from __future__ import annotations

from uuid import uuid4

import numpy as np
import pytest

from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample_query import SampleQueryRequest, SortKey
from lightly_studio.models.sort_direction import SortDirection
from lightly_studio.resolvers import collection_embedding_model_resolver, sample_embedding_resolver
from lightly_studio.transport.embedding_transport import EmbeddingTransport
from lightly_studio.transport.local.local_embedding_transport import LocalEmbeddingTransport
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_image,
    create_samples_with_embeddings,
)


@pytest.mark.usefixtures("patch_collection")
class TestLocalEmbeddingTransport:
    def test_add(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id)
        transport: EmbeddingTransport = LocalEmbeddingTransport()

        transport.add(
            collection_id=collection_id,
            embedding_model_name="my_model",
            sample_ids=(image.sample_id,),
            embeddings=np.array([[1.0, 2.0]]),
        )

        model_id = collection_embedding_model_resolver.get_model_id_by_name(
            session=session, collection_id=collection_id, embedding_model_name="my_model"
        )
        rows = sample_embedding_resolver.get_by_sample_ids(
            session=session, sample_ids=[image.sample_id], embedding_model_id=model_id
        )
        assert [list(row.embedding) for row in rows] == [[1.0, 2.0]]

    def test_get(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        embedding_model = create_embedding_model(
            session=session, collection_id=collection_id, embedding_dimension=2
        )
        images = create_samples_with_embeddings(
            session=session,
            collection_id=collection_id,
            embedding_model_id=embedding_model.embedding_model_id,
            images_and_embeddings=[
                (ImageStub(path="a.jpg", width=10), [1.0, 0.0]),
                (ImageStub(path="b.jpg", width=20), [0.0, 1.0]),
                (ImageStub(path="c.jpg", width=30), [1.0, 1.0]),
                (ImageStub(path="d.jpg", width=40), [2.0, 2.0]),
            ],
        )
        narrower_than_35 = IntegerExpr(
            field=FieldRef(table="image", name="width"),
            operator=OrdinalComparisonOperator.LT,
            value=35,
        )
        widest_first = SortKey(
            field=FieldRef(table="image", name="width"), direction=SortDirection.desc
        )
        transport: EmbeddingTransport = LocalEmbeddingTransport()

        sample_ids, embeddings = transport.get(
            collection_id=collection_id,
            embedding_model_name=embedding_model.name,
            request=SampleQueryRequest(
                query_expr=QueryExpr(match_expr=narrower_than_35), sort=[widest_first], offset=1
            ),
            limit=1,
        )

        assert sample_ids == [images[1].sample_id]
        np.testing.assert_array_equal(embeddings, [[0.0, 1.0]])

    def test_get__unknown_collection(self) -> None:
        collection_id = uuid4()
        transport: EmbeddingTransport = LocalEmbeddingTransport()

        with pytest.raises(
            NotFoundError, match=rf"^Collection with ID {collection_id} not found\.$"
        ):
            transport.get(
                collection_id=collection_id,
                embedding_model_name=None,
                request=SampleQueryRequest(),
                limit=None,
            )

    def test_get_by_sample_ids(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        embedding_model = create_embedding_model(
            session=session, collection_id=collection_id, embedding_dimension=2, set_as_default=True
        )
        images = create_samples_with_embeddings(
            session=session,
            collection_id=collection_id,
            embedding_model_id=embedding_model.embedding_model_id,
            images_and_embeddings=[
                (ImageStub(path="a.jpg"), [1.0, 0.0]),
                (ImageStub(path="b.jpg"), [0.0, 1.0]),
            ],
        )
        transport: EmbeddingTransport = LocalEmbeddingTransport()

        sample_ids, embeddings = transport.get_by_sample_ids(
            collection_id=collection_id,
            embedding_model_name=None,
            sample_ids=[images[1].sample_id, images[0].sample_id],
        )

        assert sample_ids == [images[1].sample_id, images[0].sample_id]
        np.testing.assert_array_equal(embeddings, [[0.0, 1.0], [1.0, 0.0]])
