from __future__ import annotations

from collections.abc import Callable

import pytest
from pytest_mock import MockerFixture

import lightly_studio as ls
from lightly_studio.analytics import tracking
from lightly_studio.assisted_labeling import labeling_model_registry
from lightly_studio.assisted_labeling.labeling_model_registry import LabelingModelRegistry
from lightly_studio.assisted_labeling.remote_labeling_model_runner import RemoteLabelingModelError
from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.database import db_manager
from lightly_studio.resolvers import labeling_model_resolver
from tests.assisted_labeling import helpers
from tests.assisted_labeling.helpers import StubLabelingModel

URL = "https://labeling.test"


def test_register_labeling_model(mocker: MockerFixture) -> None:
    registry = LabelingModelRegistry()
    mocker.patch.object(labeling_model_registry, "_registry", registry)
    model = StubLabelingModel(model_id="m")

    ls.register_labeling_model(model=model)

    assert registry.list_models() == [model]


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
@pytest.mark.usefixtures("patch_collection")
def test_register_labeling_model__remote(
    mocker: MockerFixture, connect_transport: Callable[[], None]
) -> None:
    registry = LabelingModelRegistry()
    mocker.patch.object(labeling_model_registry, "_registry", registry)
    connect_transport()

    with pytest.raises(RuntimeError, match=r"ls\.register_remote_labeling_model\(\)"):
        ls.register_labeling_model(model=StubLabelingModel(model_id="m"))

    assert registry.list_models() == []


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_register_remote_labeling_model(
    mocker: MockerFixture, connect_transport: Callable[[], None]
) -> None:
    session = db_manager.persistent_session()
    dataset = ImageDataset.create(name="test_dataset")
    helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="car-detector"), api_key="secret"
    )
    track = mocker.patch.object(tracking, "track")
    connect_transport()

    ls.register_remote_labeling_model(dataset=dataset, url=URL, api_key="secret")

    (saved,) = labeling_model_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset.dataset_id
    )
    assert (saved.model_id, saved.url, saved.api_key) == ("car-detector", URL, "secret")
    track.assert_called_once_with(
        event=tracking.LABELING_MODEL_REGISTERED, properties={"source": "sdk", "remote": True}
    )


@pytest.mark.usefixtures("patch_collection")
def test_register_remote_labeling_model__again_updates(mocker: MockerFixture) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="car-detector"), api_key=None
    )

    ls.register_remote_labeling_model(dataset=dataset, url=URL)
    ls.register_remote_labeling_model(dataset=dataset, url="https://other.test")

    saved = labeling_model_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert [(model.model_id, model.url) for model in saved] == [
        ("car-detector", "https://other.test")
    ]


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_register_remote_labeling_model__wrong_api_key(
    mocker: MockerFixture, connect_transport: Callable[[], None]
) -> None:
    session = db_manager.persistent_session()
    dataset = ImageDataset.create(name="test_dataset")
    helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="car-detector"), api_key="secret"
    )
    track = mocker.patch.object(tracking, "track")
    connect_transport()

    with pytest.raises(RemoteLabelingModelError, match="rejects the API key"):
        ls.register_remote_labeling_model(dataset=dataset, url=URL, api_key="wrong")

    assert (
        labeling_model_resolver.get_all_by_dataset_id(
            session=session, dataset_id=dataset.dataset_id
        )
        == []
    )
    track.assert_not_called()


@pytest.mark.usefixtures("patch_collection")
def test_register_remote_labeling_model__model_id_at_limit(mocker: MockerFixture) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="m" * 200), api_key=None
    )

    ls.register_remote_labeling_model(dataset=dataset, url=URL)

    (saved,) = labeling_model_resolver.get_all_by_dataset_id(
        session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
    )
    assert saved.model_id == "m" * 200


@pytest.mark.usefixtures("patch_collection")
def test_register_remote_labeling_model__model_id_too_long(mocker: MockerFixture) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    helpers.serve_labeling_model(
        mocker=mocker, model=StubLabelingModel(model_id="m" * 201), api_key=None
    )
    track = mocker.patch.object(tracking, "track")

    with pytest.raises(RemoteLabelingModelError, match="201 characters"):
        ls.register_remote_labeling_model(dataset=dataset, url=URL)

    assert (
        labeling_model_resolver.get_all_by_dataset_id(
            session=db_manager.persistent_session(), dataset_id=dataset.dataset_id
        )
        == []
    )
    track.assert_not_called()
