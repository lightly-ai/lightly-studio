from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.assisted_labeling.remote_labeling_model_runner import RemoteLabelingModelError
from lightly_studio.resolvers import labeling_model_resolver
from lightly_studio.transport.labeling_model_transport import LabelingModelTransport
from lightly_studio.transport.remote.http_labeling_model_transport import (
    HttpLabelingModelTransport,
)
from tests.assisted_labeling import helpers
from tests.assisted_labeling.helpers import StubLabelingModel
from tests.helpers_resolvers import create_collection

URL = "https://labeling.test"


class TestHttpLabelingModelTransport:
    def test_register_remote(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        helpers.serve_labeling_model(
            mocker=mocker, model=StubLabelingModel(model_id="car-detector"), api_key="secret"
        )
        transport: LabelingModelTransport = HttpLabelingModelTransport(client=test_client)

        transport.register_remote(dataset_id=dataset_id, url=URL, api_key="secret")

        (saved,) = labeling_model_resolver.get_all_by_dataset_id(
            session=db_session, dataset_id=dataset_id
        )
        assert (saved.model_id, saved.url, saved.api_key) == ("car-detector", URL, "secret")

    def test_register_remote__wrong_api_key(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        helpers.serve_labeling_model(
            mocker=mocker, model=StubLabelingModel(model_id="car-detector"), api_key="secret"
        )
        transport: LabelingModelTransport = HttpLabelingModelTransport(client=test_client)

        with pytest.raises(
            RemoteLabelingModelError, match=r"^The labeling server rejects the API key\.$"
        ):
            transport.register_remote(dataset_id=dataset_id, url=URL, api_key="wrong")

        assert (
            labeling_model_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
            == []
        )
