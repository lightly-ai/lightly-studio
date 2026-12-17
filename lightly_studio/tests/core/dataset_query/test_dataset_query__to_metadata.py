from __future__ import annotations

import pytest
import sqlmodel
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField, OrderByMetadataField
from lightly_studio.core.dataset_query.query_expr_conversion import UnsupportedQueryError
from lightly_studio.core.group.group_sample import GroupSample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import collection_resolver, metadata_resolver
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import ImageStub, create_collection, create_groups, create_images
from tests.resolvers.video.helpers import VideoStub, create_video

pytestmark = pytest.mark.usefixtures("both_transports")


class TestDatasetQueryToMetadata:
    def test_to_metadata(self, persistent_session: Session, mocker: MockerFixture) -> None:
        collection = create_collection(session=persistent_session)
        images = create_images(
            db_session=persistent_session,
            collection_id=collection.collection_id,
            images=[
                ImageStub(path="a.jpg", width=10),
                ImageStub(path="b.jpg", width=20),
                ImageStub(path="c.jpg", width=30),
                ImageStub(path="d.jpg", width=40),
            ],
        )
        metadata_resolver.bulk_update_metadata(
            session=persistent_session,
            sample_metadata=[
                (images[0].sample_id, {"weather": "rainy"}),
                (images[1].sample_id, {"gps": GPSCoordinate(lat=1.0, lon=2.0)}),
                (images[2].sample_id, {"weather": "sunny", "count": 3}),
                (images[3].sample_id, {"weather": "cloudy"}),
            ],
        )
        track = mocker.patch.object(tracking, "track")
        query = (
            DatasetQuery(dataset=collection)
            .match(ImageSampleField.width > 15)
            .order_by(OrderByField(ImageSampleField.width).desc())
            .slice(offset=1, limit=2)
        )

        metadata = query.to_metadata()

        assert list(metadata) == [images[2].sample_id, images[1].sample_id]
        assert metadata[images[2].sample_id] == {"weather": "sunny", "count": 3}
        gps = metadata[images[1].sample_id]["gps"]
        assert isinstance(gps, GPSCoordinate)
        assert gps.as_dict() == {"lat": 1.0, "lon": 2.0}
        track.assert_called_once_with(
            event=tracking.EXPORT_TRIGGERED,
            properties={
                "source": "sdk",
                "export_format": "metadata",
                "remote": active_transport.is_remote(),
            },
        )

    def test_to_metadata__no_matching_samples(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)

        assert DatasetQuery(dataset=collection).to_metadata() == {}

    def test_to_metadata__sample_without_metadata(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        images = create_images(
            db_session=persistent_session,
            collection_id=collection.collection_id,
            images=[ImageStub(path="a.jpg"), ImageStub(path="b.jpg")],
        )
        metadata_resolver.bulk_update_metadata(
            session=persistent_session, sample_metadata=[(images[1].sample_id, {"count": 1})]
        )

        metadata = DatasetQuery(dataset=collection).to_metadata()

        assert metadata == {images[1].sample_id: {"count": 1}}

    def test_to_metadata__videos(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session, sample_type=SampleType.VIDEO)
        video = create_video(
            session=persistent_session,
            collection_id=collection.collection_id,
            video=VideoStub(path="a.mp4"),
        )
        metadata_resolver.bulk_update_metadata(
            session=persistent_session, sample_metadata=[(video.sample_id, {"weather": "sunny"})]
        )
        query = DatasetQuery(dataset=collection, sample_class=VideoSample)

        assert query.to_metadata() == {video.sample_id: {"weather": "sunny"}}

    def test_to_metadata__groups(self, persistent_session: Session) -> None:
        collection_id, group_ids = create_groups(session=persistent_session, count=3)
        collection = collection_resolver.get_by_id(
            session=persistent_session, collection_id=collection_id
        )
        assert collection is not None
        metadata_resolver.bulk_update_metadata(
            session=persistent_session,
            sample_metadata=[
                (group_ids[0], {"score": 2}),
                (group_ids[1], {"score": 3}),
                (group_ids[2], {"score": 1}),
            ],
        )
        query = (
            DatasetQuery(dataset=collection, sample_class=GroupSample)
            .order_by(OrderByMetadataField(field_name="score").desc())
            .slice(limit=2)
        )

        metadata = query.to_metadata()

        assert list(metadata) == [group_ids[1], group_ids[0]]
        assert metadata == {group_ids[1]: {"score": 3}, group_ids[0]: {"score": 2}}

    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    def test_to_metadata__filter_by_sample_ids(self, persistent_session: Session) -> None:
        collection = create_collection(session=persistent_session)
        images = create_images(
            db_session=persistent_session,
            collection_id=collection.collection_id,
            images=[ImageStub(path="a.jpg"), ImageStub(path="b.jpg")],
        )
        metadata_resolver.bulk_update_metadata(
            session=persistent_session,
            sample_metadata=[
                (images[0].sample_id, {"count": 1}),
                (images[1].sample_id, {"count": 2}),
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
                query.to_metadata()
            return

        assert query.to_metadata() == {images[1].sample_id: {"count": 2}}
