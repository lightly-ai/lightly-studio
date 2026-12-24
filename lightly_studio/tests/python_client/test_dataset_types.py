"""The shared query operations work for each dataset type in local and remote mode."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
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
from lightly_studio.core.dataset_query import OrderByField, VideoFrameSampleField, VideoSampleField
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByMetadataField
from lightly_studio.core.mcap.group_dataset import McapGroupDataset
from lightly_studio.resolvers import group_resolver
from tests.helpers_resolvers import create_image
from tests.http_coverage import public_members
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames

# Each function creates a dataset with 3 samples.
_CreateDataset = Callable[[Session], Dataset[Any]]


def _create_image_dataset(session: Session) -> ImageDataset:
    dataset = ImageDataset.create(name="images")
    for path in ["/a.png", "/b.png", "/c.png"]:
        create_image(session=session, collection_id=dataset.collection_id, file_path_abs=path)
    return dataset


def _create_video_dataset(session: Session) -> VideoDataset:
    dataset = VideoDataset.create(name="videos")
    for path in ["/a.mp4", "/b.mp4", "/c.mp4"]:
        create_video(
            session=session, collection_id=dataset.collection_id, video=VideoStub(path=path)
        )
    return dataset


def _create_video_frame_dataset(session: Session) -> VideoFrameDataset:
    dataset = VideoDataset.create(name="videos")
    create_video_with_frames(
        session=session,
        collection_id=dataset.collection_id,
        video=VideoStub(path="/a.mp4", duration_s=1.0, fps=3.0),
    )
    return dataset.frames()


def _create_group_dataset(_session: Session) -> GroupDataset:
    dataset = GroupDataset.create(components=[("img", SampleType.IMAGE)], name="groups")
    for _ in range(3):
        dataset.add_group_sample(components={})
    return dataset


def _create_mcap_group_dataset(session: Session) -> McapGroupDataset:
    front = McapComponentSpec(
        name="front", mcap_data_type=McapDataType.VIDEO_FRAME, topic="/cam/front"
    )
    dataset = McapDataset.create(components=[front], name="recordings").group_dataset
    group_resolver.create_many(
        session=session, collection_id=dataset.collection_id, groups=[set(), set(), set()]
    )
    return dataset


_CREATE_DATASET: dict[type[Dataset[Any]], _CreateDataset] = {
    GroupDataset: _create_group_dataset,
    ImageDataset: _create_image_dataset,
    McapGroupDataset: _create_mcap_group_dataset,
    VideoDataset: _create_video_dataset,
    VideoFrameDataset: _create_video_frame_dataset,
}
_all_dataset_types = pytest.mark.parametrize("create_dataset", _CREATE_DATASET.values())


def test_all_dataset_types_are_tested() -> None:
    assert _CREATE_DATASET.keys() == set(public_members.get_concrete_subclasses(base_class=Dataset))


@_all_dataset_types
@pytest.mark.usefixtures("both_transports")
def test_query(db_session: Session, create_dataset: _CreateDataset) -> None:
    dataset = create_dataset(db_session)
    first, second, third = (sample.sample_id for sample in dataset)

    dataset[1:].add_tag("tail")

    tail = dataset.match(ImageSampleField.tags.contains("tail"))
    assert [sample.sample_id for sample in tail] == [second, third]
    assert [sample.tags for sample in dataset] == [set(), {"tail"}, {"tail"}]
    assert dataset.get_sample(first).sample_id == first


@_all_dataset_types
@pytest.mark.usefixtures("both_transports")
def test_metadata(db_session: Session, create_dataset: _CreateDataset) -> None:
    dataset = create_dataset(db_session)
    first, second, third = (sample.sample_id for sample in dataset)

    dataset.update_metadata([(first, {"score": 2}), (second, {"score": 3}), (third, {"score": 1})])

    by_score = dataset.order_by(OrderByMetadataField(field_name="score"))
    assert [sample.sample_id for sample in by_score] == [third, first, second]
    assert dataset.query().to_metadata()[second] == {"score": 3}


@_all_dataset_types
@pytest.mark.usefixtures("both_transports")
def test_sampling(db_session: Session, create_dataset: _CreateDataset) -> None:
    dataset = create_dataset(db_session)
    weights = [0.0, 1.0, 0.0]
    dataset.update_metadata(
        [(sample.sample_id, {"weight": weight}) for sample, weight in zip(dataset, weights)]
    )

    dataset.query().sampling().metadata_weighting(
        n_samples_to_select=1, sampling_result_tag_name="selected", metadata_key="weight"
    )

    assert [sample.tags for sample in dataset] == [set(), {"selected"}, set()]


@pytest.mark.parametrize("create_dataset", [_create_image_dataset, _create_video_dataset])
@pytest.mark.usefixtures("both_transports")
def test_split(db_session: Session, create_dataset: _CreateDataset) -> None:
    dataset = create_dataset(db_session)

    dataset.query().split({"train": 2, "val": 1})

    tags = [sample.tags for sample in dataset]
    assert (tags.count({"train"}), tags.count({"val"})) == (2, 1)


@pytest.mark.parametrize(
    ("create_dataset", "order_by"),
    [
        (_create_image_dataset, OrderByField(ImageSampleField.file_name)),
        (_create_video_dataset, OrderByField(VideoSampleField.file_name)),
        (_create_video_frame_dataset, OrderByField(VideoFrameSampleField.frame_number)),
    ],
)
@pytest.mark.usefixtures("both_transports")
def test_order_by_field(
    db_session: Session, create_dataset: _CreateDataset, order_by: OrderByField
) -> None:
    dataset = create_dataset(db_session)
    first, second, third = (sample.sample_id for sample in dataset)

    ordered = dataset.order_by(order_by.desc())

    assert [sample.sample_id for sample in ordered] == [third, second, first]
