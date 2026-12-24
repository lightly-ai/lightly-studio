"""The shared query operations work for each dataset type in local and remote mode."""

from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.core.dataset import Dataset
from lightly_studio.core.dataset_query import OrderByField, VideoFrameSampleField, VideoSampleField
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByMetadataField
from tests.http_coverage import public_members
from tests.python_client import dataset_factories
from tests.python_client.dataset_factories import CreateDataset

_all_dataset_types = pytest.mark.parametrize(
    "create_dataset", dataset_factories.CREATE_DATASET.values()
)


def test_all_dataset_types_are_tested() -> None:
    assert dataset_factories.CREATE_DATASET.keys() == set(
        public_members.get_concrete_subclasses(base_class=Dataset)
    )


@_all_dataset_types
@pytest.mark.usefixtures("both_transports")
def test_query(db_session: Session, create_dataset: CreateDataset) -> None:
    dataset = create_dataset(db_session)
    first, second, third = (sample.sample_id for sample in dataset)

    dataset[1:].add_tag(tag_name="tail")

    tail = dataset.match(match_expression=ImageSampleField.tags.contains(tag_name="tail"))
    assert [sample.sample_id for sample in tail] == [second, third]
    assert [sample.tags for sample in dataset] == [set(), {"tail"}, {"tail"}]
    assert dataset.get_sample(sample_id=first).sample_id == first


@_all_dataset_types
@pytest.mark.usefixtures("both_transports")
def test_metadata(db_session: Session, create_dataset: CreateDataset) -> None:
    dataset = create_dataset(db_session)
    first, second, third = (sample.sample_id for sample in dataset)

    dataset.update_metadata(
        sample_metadata=[(first, {"score": 2}), (second, {"score": 3}), (third, {"score": 1})]
    )

    by_score = dataset.order_by(OrderByMetadataField(field_name="score"))
    assert [sample.sample_id for sample in by_score] == [third, first, second]
    assert dataset.query().to_metadata()[second] == {"score": 3}


@_all_dataset_types
@pytest.mark.usefixtures("both_transports")
def test_sampling(db_session: Session, create_dataset: CreateDataset) -> None:
    dataset = create_dataset(db_session)
    weights = [0.0, 1.0, 0.0]
    dataset.update_metadata(
        sample_metadata=[
            (sample.sample_id, {"weight": weight}) for sample, weight in zip(dataset, weights)
        ]
    )

    dataset.query().sampling().metadata_weighting(
        n_samples_to_select=1, sampling_result_tag_name="selected", metadata_key="weight"
    )

    assert [sample.tags for sample in dataset] == [set(), {"selected"}, set()]


@pytest.mark.parametrize(
    "create_dataset",
    [dataset_factories.create_image_dataset, dataset_factories.create_video_dataset],
)
@pytest.mark.usefixtures("both_transports")
def test_split(db_session: Session, create_dataset: CreateDataset) -> None:
    dataset = create_dataset(db_session)

    dataset.query().split(tag_sizes={"train": 2, "val": 1})

    tags = [sample.tags for sample in dataset]
    assert (tags.count({"train"}), tags.count({"val"})) == (2, 1)


@pytest.mark.parametrize(
    ("create_dataset", "order_by"),
    [
        (dataset_factories.create_image_dataset, OrderByField(ImageSampleField.file_name)),
        (dataset_factories.create_video_dataset, OrderByField(VideoSampleField.file_name)),
        (
            dataset_factories.create_video_frame_dataset,
            OrderByField(VideoFrameSampleField.frame_number),
        ),
    ],
)
@pytest.mark.usefixtures("both_transports")
def test_order_by_field(
    db_session: Session, create_dataset: CreateDataset, order_by: OrderByField
) -> None:
    dataset = create_dataset(db_session)
    first, second, third = (sample.sample_id for sample in dataset)

    ordered = dataset.order_by(order_by.desc())

    assert [sample.sample_id for sample in ordered] == [third, second, first]
