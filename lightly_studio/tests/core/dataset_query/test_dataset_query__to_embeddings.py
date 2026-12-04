from __future__ import annotations

import numpy as np
import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.models.collection import SampleType
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_sample_embedding,
    create_samples_with_embeddings,
)
from tests.resolvers.video.helpers import VideoStub, create_video

pytestmark = pytest.mark.usefixtures("both_transports")


@pytest.mark.remote_unsupported(reason="The HTTP transport cannot get embeddings yet.")
class TestDatasetQueryToEmbeddings:
    def test_to_embeddings(self, persistent_session: Session, mocker: MockerFixture) -> None:
        collection = create_collection(session=persistent_session)
        embedding_model = create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        )
        images = create_samples_with_embeddings(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_id=embedding_model.embedding_model_id,
            images_and_embeddings=[
                (ImageStub(path="a.jpg", width=10), [1.0, 0.0]),
                (ImageStub(path="b.jpg", width=20), [0.0, 1.0]),
                (ImageStub(path="c.jpg", width=30), [1.0, 1.0]),
                (ImageStub(path="d.jpg", width=40), [2.0, 2.0]),
            ],
        )
        track = mocker.patch.object(tracking, "track")
        query = (
            DatasetQuery(dataset=collection)
            .match(ImageSampleField.width > 15)
            .order_by(OrderByField(ImageSampleField.width).desc())
            .slice(offset=1, limit=2)
        )

        sample_ids, embeddings = query.to_embeddings(embedding_model_name="my_model")

        assert sample_ids == [images[2].sample_id, images[1].sample_id]
        assert embeddings.dtype == np.float32
        np.testing.assert_array_equal(embeddings, [[1.0, 1.0], [0.0, 1.0]])
        track.assert_called_once_with(
            event=tracking.EXPORT_TRIGGERED,
            properties={
                "source": "sdk",
                "export_format": "embeddings",
                "remote": active_transport.is_remote(),
            },
        )

    def test_to_embeddings__default_model(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="other_model",
            embedding_dimension=2,
        )
        default_model = create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="default_model",
            embedding_dimension=3,
            set_as_default=True,
        )
        images = create_samples_with_embeddings(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_id=default_model.embedding_model_id,
            images_and_embeddings=[(ImageStub(path="a.jpg"), [1.0, 2.0, 3.0])],
        )

        sample_ids, embeddings = DatasetQuery(dataset=collection).to_embeddings()

        assert sample_ids == [images[0].sample_id]
        np.testing.assert_array_equal(embeddings, [[1.0, 2.0, 3.0]])

    def test_to_embeddings__no_matching_samples(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        )

        sample_ids, embeddings = DatasetQuery(dataset=collection).to_embeddings(
            embedding_model_name="my_model"
        )

        assert sample_ids == []
        assert embeddings.shape == (0, 2)

    def test_to_embeddings__unknown_model(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)

        with pytest.raises(ValueError, match=r"`my_model` not found"):
            DatasetQuery(dataset=collection).to_embeddings(embedding_model_name="my_model")

    @pytest.mark.local_only
    def test_to_embeddings__videos(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
        embedding_model = create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        )
        video = create_video(
            session=persistent_session,
            collection_id=collection.collection_id,
            video=VideoStub(path="a.mp4"),
        )
        create_sample_embedding(
            session=persistent_session,
            sample_id=video.sample_id,
            embedding_model_id=embedding_model.embedding_model_id,
            embedding=[1.0, 2.0],
        )
        query = DatasetQuery(dataset=collection, sample_class=VideoSample)

        sample_ids, embeddings = query.to_embeddings(embedding_model_name="my_model")

        assert sample_ids == [video.sample_id]
        np.testing.assert_array_equal(embeddings, [[1.0, 2.0]])
