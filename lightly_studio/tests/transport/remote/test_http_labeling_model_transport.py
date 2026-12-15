from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from lightly_studio_serve import server
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.assisted_labeling.remote_labeling_model_runner import RemoteLabelingModelError
from lightly_studio.embed.remote import connection
from lightly_studio.resolvers import labeling_model_resolver
from lightly_studio.transport.labeling_model_transport import LabelingModelTransport
from lightly_studio.transport.remote.http_labeling_model_transport import (
    HttpLabelingModelTransport,
)
from tests.assisted_labeling.helpers import StubLabelingModel
from tests.helpers_resolvers import create_collection

URL = "https://labeling.test"


class TestHttpLabelingModelTransport:
    def test_register_remote(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        _serve(mocker=mocker, model_id="car-detector", api_key="secret")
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
        _serve(mocker=mocker, model_id="car-detector", api_key="secret")
        transport = HttpLabelingModelTransport(client=test_client)

        with pytest.raises(
            RemoteLabelingModelError, match=r"^The labeling server rejects the API key\.$"
        ):
            transport.register_remote(dataset_id=dataset_id, url=URL, api_key="wrong")

        assert (
            labeling_model_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
            == []
        )


def _serve(mocker: MockerFixture, model_id: str, api_key: str | None) -> None:
    """Serve a model to every client that ``connection.build_client`` opens."""
    mocker.patch.object(
        connection,
        "build_client",
        side_effect=lambda url: TestClient(
            server.create_app(labeling_model=StubLabelingModel(model_id=model_id), api_key=api_key),
            base_url=url,
            follow_redirects=False,
        ),
    )
