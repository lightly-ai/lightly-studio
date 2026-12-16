from collections.abc import Callable
from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.core.group.group_dataset import GroupDataset
from lightly_studio.core.group.group_sample import GroupSample
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.mcap.mcap_sample import McapSample
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.models.collection import SampleType
from lightly_studio.models.video import VideoFrameCreate
from lightly_studio.resolvers import collection_resolver, group_resolver, video_frame_resolver
from tests.helpers_resolvers import create_collection, create_image, create_mcap, to_sample
from tests.resolvers.video.helpers import VideoStub, create_video


class TestGroupSample:
    def test_getitem(self, persistent_session: Session) -> None:
        group_collection = create_collection(
            session=persistent_session, sample_type=SampleType.GROUP
        )
        components = collection_resolver.create_group_components(
            session=persistent_session,
            parent_collection_id=group_collection.collection_id,
            components=[
                ("img", SampleType.IMAGE),
                ("vid", SampleType.VIDEO),
                ("mcap", SampleType.MCAP),
                ("extra", SampleType.IMAGE),
            ],
        )
        image = create_image(
            session=persistent_session,
            collection_id=components["img"].collection_id,
            file_path_abs="front_0.jpg",
        )
        video = create_video(
            session=persistent_session,
            collection_id=components["vid"].collection_id,
            video=VideoStub(path="back_0.mp4"),
        )
        mcap = create_mcap(
            session=persistent_session,
            collection_id=components["mcap"].collection_id,
            channel_id=3,
        )
        group = _create_group_sample(
            session=persistent_session,
            collection_id=group_collection.collection_id,
            component_ids={image.sample_id, video.sample_id, mcap.sample_id},
        )

        image_sample = group["img"]
        assert isinstance(image_sample, ImageSample)
        assert image_sample.sample_id == image.sample_id
        assert image_sample.file_name == "front_0.jpg"

        video_sample = group["vid"]
        assert isinstance(video_sample, VideoSample)
        assert video_sample.sample_id == video.sample_id
        assert video_sample.file_name == "back_0.mp4"

        mcap_sample = group["mcap"]
        assert isinstance(mcap_sample, McapSample)
        assert mcap_sample.sample_id == mcap.sample_id
        assert mcap_sample.channel_id == 3

        assert group["extra"] is None

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    def test_getitem__transport(
        self, persistent_session: Session, connect_transport: Callable[[], None]
    ) -> None:
        group_collection = create_collection(
            session=persistent_session, sample_type=SampleType.GROUP, collection_name="groups"
        )
        components = collection_resolver.create_group_components(
            session=persistent_session,
            parent_collection_id=group_collection.collection_id,
            components=[("img", SampleType.IMAGE), ("extra", SampleType.IMAGE)],
        )
        image = create_image(
            session=persistent_session,
            collection_id=components["img"].collection_id,
            file_path_abs="front_0.jpg",
        )
        [group_id] = group_resolver.create_many(
            session=persistent_session,
            collection_id=group_collection.collection_id,
            groups=[{image.sample_id}],
        )
        connect_transport()
        group = GroupDataset.load(name="groups").get_sample(sample_id=group_id)

        image_sample = group["img"]

        assert isinstance(image_sample, ImageSample)
        assert (image_sample.sample_id, image_sample.file_name) == (image.sample_id, "front_0.jpg")
        assert group["extra"] is None
        with pytest.raises(KeyError, match="non_existing"):
            group["non_existing"]

    def test_getitem__unknown_key(self, persistent_session: Session) -> None:
        group_collection = create_collection(
            session=persistent_session, sample_type=SampleType.GROUP
        )
        collection_resolver.create_group_components(
            session=persistent_session,
            parent_collection_id=group_collection.collection_id,
            components=[("img", SampleType.IMAGE)],
        )
        group = _create_group_sample(
            session=persistent_session,
            collection_id=group_collection.collection_id,
            component_ids=set(),
        )

        with pytest.raises(KeyError, match="non_existing"):
            group["non_existing"]

    def test_getitem__group_component(self, persistent_session: Session) -> None:
        outer_collection = create_collection(
            session=persistent_session, sample_type=SampleType.GROUP
        )
        outer_components = collection_resolver.create_group_components(
            session=persistent_session,
            parent_collection_id=outer_collection.collection_id,
            components=[("inner", SampleType.GROUP)],
        )
        inner_components = collection_resolver.create_group_components(
            session=persistent_session,
            parent_collection_id=outer_components["inner"].collection_id,
            components=[("img", SampleType.IMAGE)],
        )
        image = create_image(
            session=persistent_session,
            collection_id=inner_components["img"].collection_id,
            file_path_abs="front_0.jpg",
        )
        inner_id = group_resolver.create_many(
            session=persistent_session,
            collection_id=outer_components["inner"].collection_id,
            groups=[{image.sample_id}],
        )[0]
        group = _create_group_sample(
            session=persistent_session,
            collection_id=outer_collection.collection_id,
            component_ids={inner_id},
        )

        inner_group = group["inner"]

        assert isinstance(inner_group, GroupSample)
        assert inner_group.sample_id == inner_id
        image_sample = inner_group["img"]
        assert isinstance(image_sample, ImageSample)
        assert image_sample.sample_id == image.sample_id

    def test_getitem__video_frame_component(self, persistent_session: Session) -> None:
        group_collection = create_collection(
            session=persistent_session, sample_type=SampleType.GROUP
        )
        components = collection_resolver.create_group_components(
            session=persistent_session,
            parent_collection_id=group_collection.collection_id,
            components=[("frame", SampleType.VIDEO_FRAME)],
        )
        video_collection = create_collection(
            session=persistent_session, sample_type=SampleType.VIDEO
        )
        video = create_video(
            session=persistent_session,
            collection_id=video_collection.collection_id,
            video=VideoStub(path="back_0.mp4"),
        )
        frame_id = video_frame_resolver.create_many(
            session=persistent_session,
            collection_id=components["frame"].collection_id,
            samples=[
                VideoFrameCreate(
                    frame_number=0,
                    frame_timestamp_s=0.0,
                    frame_timestamp_pts=0,
                    parent_sample_id=video.sample_id,
                )
            ],
        )[0]
        group = _create_group_sample(
            session=persistent_session,
            collection_id=group_collection.collection_id,
            component_ids={frame_id},
        )

        with pytest.raises(NotImplementedError, match="'frame' is not supported yet"):
            group["frame"]


def _create_group_sample(
    session: Session, collection_id: UUID, component_ids: set[UUID]
) -> GroupSample:
    group_id = group_resolver.create_many(
        session=session, collection_id=collection_id, groups=[component_ids]
    )[0]
    group_table = group_resolver.get_by_id(session=session, sample_id=group_id)
    assert group_table is not None
    return to_sample(session=session, row=group_table, sample_class=GroupSample)
