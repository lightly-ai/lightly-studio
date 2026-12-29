from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

import lightly_studio as ls
from lightly_studio.analytics import tracking
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import attribute_resolver
from tests.helpers_resolvers import create_collection


class TestSingleChoiceAttribute:
    def test_init__options_as_string(self) -> None:
        with pytest.raises(ValueError, match="'parked' must be a list of names, not a string"):
            ls.SingleChoiceAttribute(name="parked", options="yes")  # type: ignore[arg-type]

    def test_init__option_is_not_a_string(self) -> None:
        with pytest.raises(ValueError, match="'lanes' must be strings, but 2 is not"):
            ls.SingleChoiceAttribute(name="lanes", options=["1", 2])  # type: ignore[list-item]


def test_add_attributes__image_dataset(persistent_session: Session, mocker: MockerFixture) -> None:
    create_collection(session=persistent_session, collection_name="images")
    dataset = ls.ImageDataset.load(name="images")
    spy_track = mocker.patch.object(tracking, "track")

    dataset.add_attributes(
        attributes=[
            ls.SingleChoiceAttribute(name="visibility", options=["poor", "good"]),
            ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
        ]
    )

    assert {
        attribute.name: [option.name for option in attribute.options]
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=persistent_session, dataset_id=dataset.dataset_id
        )
    } == {
        "visibility": ["poor", "good"],
        "parked": ["yes", "no"],
    }
    spy_track.assert_called_once_with(
        event="attribute_created",
        properties={
            "source": "sdk",
            "dataset_id": str(dataset.dataset_id),
            "single_choice_count": 2,
            "remote": False,
        },
    )


def test_add_attributes__video_dataset(persistent_session: Session) -> None:
    create_collection(
        session=persistent_session, collection_name="videos", sample_type=SampleType.VIDEO
    )
    dataset = ls.VideoDataset.load(name="videos")

    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])]
    )

    assert {
        attribute.name: [option.name for option in attribute.options]
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=persistent_session, dataset_id=dataset.dataset_id
        )
    } == {"parked": ["yes", "no"]}


def test_add_attributes__mcap_dataset(persistent_session: Session, mocker: MockerFixture) -> None:
    dataset = ls.McapDataset.create(
        name="recordings",
        components=[
            ls.McapComponentSpec(
                name="lidar",
                mcap_data_type=ls.McapDataType.POINT_CLOUD,
                topic="/lidar/points",
                frame_id="lidar",
            )
        ],
    )
    spy_track = mocker.patch.object(tracking, "track")

    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])]
    )

    assert {
        attribute.name: [option.name for option in attribute.options]
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=persistent_session, dataset_id=dataset.dataset_id
        )
    } == {"parked": ["yes", "no"]}
    spy_track.assert_called_once_with(
        event="attribute_created",
        properties={
            "source": "sdk",
            "dataset_id": str(dataset.dataset_id),
            "single_choice_count": 1,
            "remote": False,
        },
    )


def test_add_attributes__no_attribute_created(
    persistent_session: Session, mocker: MockerFixture
) -> None:
    create_collection(session=persistent_session, collection_name="images")
    dataset = ls.ImageDataset.load(name="images")
    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="visibility", options=["poor", "good"])]
    )
    spy_track = mocker.patch.object(tracking, "track")

    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="visibility", options=["poor", "fair", "good"])]
    )

    assert {
        attribute.name: [option.name for option in attribute.options]
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=persistent_session, dataset_id=dataset.dataset_id
        )
    } == {"visibility": ["poor", "good", "fair"]}
    spy_track.assert_not_called()


def test_add_attributes__error(persistent_session: Session, mocker: MockerFixture) -> None:
    create_collection(session=persistent_session, collection_name="images")
    dataset = ls.ImageDataset.load(name="images")
    spy_track = mocker.patch.object(tracking, "track")

    with pytest.raises(ValueError, match="'visibility' must have at least one option"):
        dataset.add_attributes(
            attributes=[
                ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
                ls.SingleChoiceAttribute(name="visibility", options=[]),
            ]
        )

    assert {
        attribute.name: [option.name for option in attribute.options]
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=persistent_session, dataset_id=dataset.dataset_id
        )
    } == {}
    spy_track.assert_not_called()
