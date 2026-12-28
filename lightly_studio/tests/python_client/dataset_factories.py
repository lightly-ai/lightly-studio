"""Functions that create a small dataset of each dataset type."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlmodel import Session

from lightly_studio import (
    GroupDataset,
    ImageDataset,
    McapComponentSpec,
    McapDataset,
    McapDataType,
    SampleType,
    VideoDataset,
    VideoFrameDataset,
)
from lightly_studio.core.dataset import Dataset
from lightly_studio.core.mcap.group_dataset import McapGroupDataset
from lightly_studio.resolvers import group_resolver
from tests.helpers_resolvers import create_image
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames

# Each function creates a dataset with 3 samples.
CreateDataset = Callable[[Session], Dataset[Any]]


def create_image_dataset(session: Session) -> ImageDataset:
    dataset = ImageDataset.create(name="images")
    for path in ["/a.png", "/b.png", "/c.png"]:
        create_image(session=session, collection_id=dataset.collection_id, file_path_abs=path)
    return dataset


def create_video_dataset(session: Session) -> VideoDataset:
    dataset = VideoDataset.create(name="videos")
    for path in ["/a.mp4", "/b.mp4", "/c.mp4"]:
        create_video(
            session=session, collection_id=dataset.collection_id, video=VideoStub(path=path)
        )
    return dataset


def create_video_frame_dataset(session: Session) -> VideoFrameDataset:
    dataset = VideoDataset.create(name="videos")
    create_video_with_frames(
        session=session,
        collection_id=dataset.collection_id,
        video=VideoStub(path="/a.mp4", duration_s=1.0, fps=3.0),
    )
    return dataset.frames()


def create_group_dataset(_session: Session) -> GroupDataset:
    dataset = GroupDataset.create(components=[("img", SampleType.IMAGE)], name="groups")
    for _ in range(3):
        dataset.add_group_sample(components={})
    return dataset


def create_mcap_group_dataset(session: Session) -> McapGroupDataset:
    front = McapComponentSpec(
        name="front", mcap_data_type=McapDataType.VIDEO_FRAME, topic="/cam/front"
    )
    dataset = McapDataset.create(components=[front], name="recordings").group_dataset
    group_resolver.create_many(
        session=session, collection_id=dataset.collection_id, groups=[set(), set(), set()]
    )
    return dataset


CREATE_DATASET: dict[type[Dataset[Any]], CreateDataset] = {
    GroupDataset: create_group_dataset,
    ImageDataset: create_image_dataset,
    McapGroupDataset: create_mcap_group_dataset,
    VideoDataset: create_video_dataset,
    VideoFrameDataset: create_video_frame_dataset,
}
