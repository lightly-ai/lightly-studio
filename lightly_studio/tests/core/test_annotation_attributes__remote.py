"""Tests of `add_attributes` that need a remote server."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

import lightly_studio as ls
from lightly_studio.analytics import tracking
from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from tests.api.dependencies import helpers as api_helpers
from tests.helpers_resolvers import create_collection


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
def test_add_attributes__without_permission(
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
