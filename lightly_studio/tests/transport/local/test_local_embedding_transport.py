from __future__ import annotations

import numpy as np
import pytest

from lightly_studio.database import db_manager
from lightly_studio.resolvers import collection_embedding_model_resolver, sample_embedding_resolver
from lightly_studio.transport.embedding_transport import EmbeddingTransport
from lightly_studio.transport.local.local_embedding_transport import LocalEmbeddingTransport
from tests.helpers_resolvers import create_collection, create_image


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
