from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

import lightly_studio as ls
from lightly_studio.analytics import tracking
from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes import webapp
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import attribute_resolver
from lightly_studio.transport import active_transport
from tests.api.dependencies import helpers as api_helpers
from tests.helpers_resolvers import create_collection


class TestSingleChoiceAttribute:
    def test_init__options_as_string(self) -> None:
        with pytest.raises(
            ValueError,
            match="'parked' must be a sequence of names, such as a list, but the type is 'str'",
        ):
            ls.SingleChoiceAttribute(name="parked", options="yes")

    def test_init__options_as_set(self) -> None:
        # The order of a set changes between runs, and users see the order of the options.
        invalid_options: Any = {"poor", "fair", "good"}

        with pytest.raises(
            ValueError,
            match="'visibility' must be a sequence of names, such as a list, but the type is 'set'",
        ):
            ls.SingleChoiceAttribute(name="visibility", options=invalid_options)

    def test_init__option_is_not_a_string(self) -> None:
        invalid_options: Any = ["1", 2]

        with pytest.raises(ValueError, match="'lanes' must be strings, but 2 is not"):
            ls.SingleChoiceAttribute(name="lanes", options=invalid_options)


@pytest.mark.usefixtures("both_transports")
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
            "remote": active_transport.is_remote(),
        },
    )


@pytest.mark.usefixtures("both_transports")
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


@pytest.mark.usefixtures("both_transports")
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
            "remote": active_transport.is_remote(),
        },
    )


@pytest.mark.usefixtures("both_transports")
def test_add_attributes__only_new_options(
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
    spy_track.assert_called_once_with(
        event="attribute_updated",
        properties={
            "source": "sdk",
            "dataset_id": str(dataset.dataset_id),
            "single_choice_count": 1,
            "remote": active_transport.is_remote(),
        },
    )


@pytest.mark.usefixtures("both_transports")
def test_add_attributes__new_attribute_and_new_option(
    persistent_session: Session, mocker: MockerFixture
) -> None:
    create_collection(session=persistent_session, collection_name="images")
    dataset = ls.ImageDataset.load(name="images")
    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="visibility", options=["poor", "good"])]
    )
    spy_track = mocker.patch.object(tracking, "track")

    dataset.add_attributes(
        attributes=[
            ls.SingleChoiceAttribute(name="visibility", options=["poor", "fair", "good"]),
            ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
        ]
    )

    assert [call.kwargs["event"] for call in spy_track.call_args_list] == [
        "attribute_created",
        "attribute_updated",
    ]


@pytest.mark.usefixtures("both_transports")
def test_add_attributes__nothing_missing(
    persistent_session: Session, mocker: MockerFixture
) -> None:
    create_collection(session=persistent_session, collection_name="images")
    dataset = ls.ImageDataset.load(name="images")
    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="visibility", options=["poor", "good"])]
    )
    spy_track = mocker.patch.object(tracking, "track")

    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="visibility", options=["poor", "good"])]
    )

    spy_track.assert_not_called()


@pytest.mark.usefixtures("both_transports")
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


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
def test_add_attributes__remote_events(
    connect_transport: Callable[[], None], persistent_session: Session, mocker: MockerFixture
) -> None:
    create_collection(session=persistent_session, collection_name="images")
    connect_transport()
    dataset = ls.ImageDataset.load(name="images")
    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="visibility", options=["poor", "good"])]
    )
    spy_track = mocker.patch.object(tracking, "track")

    dataset.add_attributes(
        attributes=[
            ls.SingleChoiceAttribute(name="visibility", options=["fair"]),
            ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
            ls.SingleChoiceAttribute(name="occluded", options=["yes", "no"]),
        ]
    )

    assert spy_track.call_args_list == [
        mocker.call(
            event="attribute_created",
            properties={
                "source": "sdk",
                "dataset_id": str(dataset.dataset_id),
                "single_choice_count": 2,
                "remote": True,
            },
        ),
        mocker.call(
            event="attribute_updated",
            properties={
                "source": "sdk",
                "dataset_id": str(dataset.dataset_id),
                "single_choice_count": 1,
                "remote": True,
            },
        ),
    ]


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
def test_add_attributes__remote_without_permission(
    connect_transport: Callable[[], None], persistent_session: Session, mocker: MockerFixture
) -> None:
    create_collection(session=persistent_session, collection_name="images")
    connect_transport()
    dataset = ls.ImageDataset.load(name="images")
    app.dependency_overrides[authorization.get_policy] = api_helpers.get_deny_all_policy
    spy_track = mocker.patch.object(tracking, "track")

    with pytest.raises(PermissionError, match="Your role does not allow this action"):
        dataset.add_attributes(
            attributes=[ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])]
        )

    assert dataset.get_attributes() == []
    spy_track.assert_not_called()


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
def test_add_attributes__server_without_attributes(
    connect_transport: Callable[[], None], persistent_session: Session, mocker: MockerFixture
) -> None:
    create_collection(session=persistent_session, collection_name="images")
    connect_transport()
    dataset = ls.ImageDataset.load(name="images")
    attributes_path = "/api/v1/datasets/{dataset_id}/attributes:add"
    old_routes = [r for r in app.router.routes if getattr(r, "path", None) != attributes_path]
    mocker.patch.object(app.router, "routes", old_routes)
    spy_track = mocker.patch.object(tracking, "track")

    with pytest.raises(NotImplementedError, match=r"does not support POST .* Upgrade the server"):
        dataset.add_attributes(
            attributes=[ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])]
        )

    spy_track.assert_not_called()


@pytest.mark.usefixtures("both_transports")
def test_get_attributes__image_dataset(persistent_session: Session, mocker: MockerFixture) -> None:
    create_collection(session=persistent_session, collection_name="images")
    dataset = ls.ImageDataset.load(name="images")
    # The creation order and the display order are not alphabetical.
    dataset.add_attributes(
        attributes=[
            ls.SingleChoiceAttribute(name="visibility", options=["poor", "good"]),
            ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
        ]
    )
    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="visibility", options=["fair"])]
    )
    spy_track = mocker.patch.object(tracking, "track")

    assert dataset.get_attributes() == [
        ls.SingleChoiceAttribute(name="visibility", options=["poor", "good", "fair"]),
        ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
    ]
    spy_track.assert_not_called()


@pytest.mark.usefixtures("both_transports")
def test_get_attributes__video_dataset(persistent_session: Session) -> None:
    create_collection(
        session=persistent_session, collection_name="videos", sample_type=SampleType.VIDEO
    )
    dataset = ls.VideoDataset.load(name="videos")
    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])]
    )

    assert dataset.get_attributes() == [
        ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])
    ]


@pytest.mark.usefixtures("persistent_session", "both_transports")
def test_get_attributes__mcap_dataset(
    mocker: MockerFixture,
) -> None:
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
    dataset.add_attributes(
        attributes=[ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])]
    )
    spy_track = mocker.patch.object(tracking, "track")

    assert dataset.get_attributes() == [
        ls.SingleChoiceAttribute(name="parked", options=["yes", "no"])
    ]
    spy_track.assert_not_called()


@pytest.mark.usefixtures("both_transports")
def test_get_attributes__no_attributes(persistent_session: Session) -> None:
    create_collection(session=persistent_session, collection_name="images")
    dataset = ls.ImageDataset.load(name="images")

    assert dataset.get_attributes() == []


@pytest.mark.usefixtures("both_transports")
def test_get_attributes__copy_to_other_dataset(persistent_session: Session) -> None:
    create_collection(session=persistent_session, collection_name="source")
    create_collection(session=persistent_session, collection_name="target")
    source = ls.ImageDataset.load(name="source")
    target = ls.ImageDataset.load(name="target")
    source.add_attributes(
        attributes=[
            ls.SingleChoiceAttribute(name="visibility", options=["poor", "fair", "good"]),
            ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
        ]
    )

    target.add_attributes(attributes=source.get_attributes())

    assert target.get_attributes() == [
        ls.SingleChoiceAttribute(name="visibility", options=["poor", "fair", "good"]),
        ls.SingleChoiceAttribute(name="parked", options=["yes", "no"]),
    ]


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
def test_get_attributes__server_without_attributes(
    connect_transport: Callable[[], None],
    persistent_session: Session,
    tmp_path: Path,
    mocker: MockerFixture,
) -> None:
    create_collection(session=persistent_session, collection_name="images")
    connect_transport()
    dataset = ls.ImageDataset.load(name="images")
    # An old server does not have the route, so its webapp answers with the index page.
    index_file = tmp_path / "index.html"
    index_file.write_text("<!doctype html><html></html>")
    mocker.patch.object(webapp, "index_file", index_file)
    attributes_path = "/api/v1/datasets/{dataset_id}/attributes"
    old_routes = [r for r in app.router.routes if getattr(r, "path", None) != attributes_path]
    mocker.patch.object(app.router, "routes", old_routes)

    with pytest.raises(NotImplementedError, match=r"does not support GET .* Upgrade the server"):
        dataset.get_attributes()
