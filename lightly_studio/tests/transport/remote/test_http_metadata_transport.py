from __future__ import annotations

import math
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import metadata_resolver
from lightly_studio.transport.metadata_transport import MetadataTransport
from lightly_studio.transport.remote import http_metadata_transport, http_requests
from lightly_studio.transport.remote.http_metadata_transport import HttpMetadataTransport
from tests.helpers_resolvers import create_collection, create_image


class TestHttpMetadataTransport:
    def test_get(self, test_client: TestClient) -> None:
        transport: MetadataTransport = HttpMetadataTransport(client=test_client)

        with pytest.raises(NotImplementedError):
            transport.get(sample_ids=[])

    def test_query(self, test_client: TestClient) -> None:
        transport: MetadataTransport = HttpMetadataTransport(client=test_client)

        with pytest.raises(NotImplementedError):
            transport.query(collection_id=uuid4(), request=SampleQueryRequest(), limit=None)

    def test_update__in_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_metadata_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 2)
        collection_id = create_collection(session=db_session).collection_id
        a, b, c = (
            create_image(
                session=db_session, collection_id=collection_id, file_path_abs=path
            ).sample_id
            for path in ["/a.png", "/b.png", "/c.png"]
        )
        transport: MetadataTransport = HttpMetadataTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        transport.update(
            sample_metadata=[
                (a, {"score": 0.5}),
                (b, {"score": 1}),
                (c, {"location": GPSCoordinate(lat=1.5, lon=2.5)}),
            ]
        )

        rows = metadata_resolver.get_by_sample_ids(session=db_session, sample_ids=[a, b, c])
        values = {row.sample_id: {key: row.get_value(key=key) for key in row.data} for row in rows}
        assert values[a] == {"score": 0.5}
        assert values[b] == {"score": 1}
        location = values[c]["location"]
        assert isinstance(location, GPSCoordinate)
        assert (location.lat, location.lon) == (1.5, 2.5)
        assert [len(call.kwargs["body"]["samples"]) for call in post_spy.call_args_list] == [2, 1]

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_update__not_finite(
        self, test_client: TestClient, db_session: Session, value: float
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        sample_id = create_image(session=db_session, collection_id=collection_id).sample_id
        transport: MetadataTransport = HttpMetadataTransport(client=test_client)

        with pytest.raises(ValueError, match=r"NaN and infinity are not supported over HTTP\."):
            transport.update(sample_metadata=[(sample_id, {"score": value})])

        assert metadata_resolver.get_by_sample_id(session=db_session, sample_id=sample_id) is None
