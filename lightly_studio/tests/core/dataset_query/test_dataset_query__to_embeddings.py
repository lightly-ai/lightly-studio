from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import numpy as np
import pytest
import sqlmodel
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.core.dataset_query.query_expr_conversion import UnsupportedQueryError
from lightly_studio.core.dataset_query.video_frame_sample_field import VideoFrameSampleField
from lightly_studio.core.dataset_query.video_sample_field import VideoSampleField
from lightly_studio.core.group.group_sample import GroupSample
from lightly_studio.core.video.video_frame_sample import VideoFrameSample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import collection_resolver
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_groups,
    create_sample_embedding,
    create_samples_with_embeddings,
)
from tests.resolvers.video.helpers import (
    VideoStub,
    create_video,
    create_video_with_frames,
    create_video_with_sample_id,
)

pytestmark = pytest.mark.usefixtures("both_transports")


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

    def test_to_embeddings__videos(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
        embedding_model = create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        )
        videos = [
            create_video(
                session=persistent_session,
                collection_id=collection.collection_id,
                video=VideoStub(path=path, width=width),
            )
            for path, width in [("a.mp4", 100), ("b.mp4", 300), ("c.mp4", 200)]
        ]
        for video, embedding in zip(videos, [[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]):
            create_sample_embedding(
                session=persistent_session,
                sample_id=video.sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=embedding,
            )
        query = (
            DatasetQuery(dataset=collection, sample_class=VideoSample)
            .match(VideoSampleField.width > 150)
            .order_by(OrderByField(VideoSampleField.width).desc())
        )

        sample_ids, embeddings = query.to_embeddings(embedding_model_name="my_model")

        assert sample_ids == [videos[1].sample_id, videos[2].sample_id]
        np.testing.assert_array_equal(embeddings, [[0.0, 1.0], [1.0, 1.0]])

    @pytest.mark.local_only
    def test_to_embeddings__videos__order_of_iteration(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
        embedding_model = create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        )
        # The sample ID order is not the order of creation time.
        for sample_id, day in ((1, 3), (2, 2), (3, 1)):
            video = create_video_with_sample_id(
                session=persistent_session,
                collection_id=collection.collection_id,
                sample_id=UUID(int=sample_id),
                created_at=datetime(2024, 1, day, tzinfo=timezone.utc),
            )
            create_sample_embedding(
                session=persistent_session,
                sample_id=video.sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=[1.0, 0.0],
            )
        query = DatasetQuery(dataset=collection, sample_class=VideoSample)[:2]

        sample_ids, _ = query.to_embeddings(embedding_model_name="my_model")

        assert sample_ids == [sample.sample_id for sample in query]
        assert sample_ids == [UUID(int=3), UUID(int=2)]

    def test_to_embeddings__video_frames(self, persistent_session: Session) -> None:
        video_collection = create_collection(
            session=persistent_session, sample_type=SampleType.VIDEO
        )
        # The video has 3 frames.
        video = create_video_with_frames(
            session=persistent_session,
            collection_id=video_collection.collection_id,
            video=VideoStub(path="a.mp4", duration_s=0.3, fps=10.0),
        )
        collection = collection_resolver.get_by_id(
            session=persistent_session, collection_id=video.video_frames_collection_id
        )
        assert collection is not None
        embedding_model = create_embedding_model(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        )
        for sample_id, embedding in zip(
            video.frame_sample_ids, [[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]
        ):
            create_sample_embedding(
                session=persistent_session,
                sample_id=sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=embedding,
            )
        query = DatasetQuery(dataset=collection, sample_class=VideoFrameSample).match(
            VideoFrameSampleField.frame_number > 0
        )

        sample_ids, embeddings = query.to_embeddings(embedding_model_name="my_model")

        assert sample_ids == video.frame_sample_ids[1:]
        np.testing.assert_array_equal(embeddings, [[0.0, 1.0], [1.0, 1.0]])

    def test_to_embeddings__groups(self, persistent_session: Session) -> None:
        collection_id, group_ids = create_groups(session=persistent_session, count=2)
        collection = collection_resolver.get_by_id(
            session=persistent_session, collection_id=collection_id
        )
        assert collection is not None
        embedding_model = create_embedding_model(
            session=persistent_session,
            collection_id=collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        )
        for sample_id, embedding in zip(group_ids, [[1.0, 0.0], [0.0, 1.0]]):
            create_sample_embedding(
                session=persistent_session,
                sample_id=sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=embedding,
            )
        query = DatasetQuery(dataset=collection, sample_class=GroupSample)

        sample_ids, embeddings = query.to_embeddings(embedding_model_name="my_model")

        assert sample_ids == list(query.iter_sample_ids())
        embedding_by_id = dict(zip(sample_ids, embeddings.tolist()))
        assert embedding_by_id == {group_ids[0]: [1.0, 0.0], group_ids[1]: [0.0, 1.0]}

    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    def test_to_embeddings__filter_by_sample_ids(self, persistent_session: Session) -> None:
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
                (ImageStub(path="a.jpg"), [1.0, 0.0]),
                (ImageStub(path="b.jpg"), [0.0, 1.0]),
            ],
        )
        sample_ids_subquery = sqlmodel.select(SampleTable.sample_id).where(
            SampleTable.sample_id == images[1].sample_id
        )
        query = DatasetQuery(dataset=collection).filter_by_sample_ids(sample_ids_subquery)

        if active_transport.is_remote():
            with pytest.raises(
                UnsupportedQueryError,
                match=r"^Only image, video, video frame and group queries without sample IDs",
            ):
                query.to_embeddings(embedding_model_name="my_model")
            return
        sample_ids, embeddings = query.to_embeddings(embedding_model_name="my_model")

        assert sample_ids == [images[1].sample_id]
        np.testing.assert_array_equal(embeddings, [[0.0, 1.0]])
