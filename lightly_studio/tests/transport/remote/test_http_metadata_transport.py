from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import FieldRef
from lightly_studio.models.sample_query import SampleQueryRequest, SortKey
from lightly_studio.resolvers import metadata_resolver
from lightly_studio.transport.metadata_transport import MetadataTransport
from lightly_studio.transport.remote import http_metadata_transport, http_requests
from lightly_studio.transport.remote.http_metadata_transport import HttpMetadataTransport
from tests.helpers_resolvers import create_collection, create_image


class TestHttpMetadataTransport:
    def test_get__in_batches(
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
        metadata_resolver.bulk_update_metadata(
            session=db_session,
            sample_metadata=[(c, {"weather": "sunny"}), (a, {"gps": GPSCoordinate(lat=1, lon=2)})],
        )
        transport: MetadataTransport = HttpMetadataTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        metadata = transport.get(sample_ids=[c, b, a])

        assert list(metadata) == [c, a]
        assert metadata[c] == {"weather": "sunny"}
        gps = metadata[a]["gps"]
        assert isinstance(gps, GPSCoordinate)
        assert gps.as_dict() == {"lat": 1.0, "lon": 2.0}
        assert [call.kwargs["body"]["sample_ids"] for call in post_spy.call_args_list] == [
            [str(c), str(b)],
            [str(a)],
        ]

    def test_query(self, media_test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        a, b, c = (
            create_image(
                session=db_session, collection_id=collection_id, file_path_abs=path
            ).sample_id
            for path in ["/a.png", "/b.png", "/c.png"]
        )
        metadata_resolver.bulk_update_metadata(
            session=db_session,
            sample_metadata=[
                (a, {"weather": "rainy"}),
                (b, {"gps": GPSCoordinate(lat=1.0, lon=2.0)}),
                (c, {"weather": "sunny"}),
            ],
        )
        transport: MetadataTransport = HttpMetadataTransport(client=media_test_client)
        request = SampleQueryRequest(
            sort=[SortKey(field=FieldRef(table="image", name="file_name"))], offset=1
        )

        metadata = transport.query(collection_id=collection_id, request=request, limit=1)

        assert list(metadata) == [b]
        gps = metadata[b]["gps"]
        assert isinstance(gps, GPSCoordinate)
        assert gps.as_dict() == {"lat": 1.0, "lon": 2.0}

    def test_query__unsupported_sample_type(
        self, media_test_client: TestClient, db_session: Session
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.ANNOTATION
        ).collection_id
        transport: MetadataTransport = HttpMetadataTransport(client=media_test_client)

        with pytest.raises(ValueError, match=r"does not support samples of type annotation"):
            transport.query(collection_id=collection_id, request=SampleQueryRequest(), limit=None)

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
