from __future__ import annotations

from uuid import uuid4

import pytest

from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError
from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.query_expr import FieldRef
from lightly_studio.models.sample_query import SampleQueryRequest, SortKey
from lightly_studio.models.sort_direction import SortDirection
from lightly_studio.resolvers import metadata_resolver
from lightly_studio.transport.local.local_metadata_transport import LocalMetadataTransport
from lightly_studio.transport.metadata_transport import MetadataTransport
from tests.helpers_resolvers import create_collection, create_groups, create_image


@pytest.mark.usefixtures("patch_collection")
class TestLocalMetadataTransport:
    def test_get(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image_a = create_image(session=session, collection_id=collection_id, file_path_abs="/a")
        image_b = create_image(session=session, collection_id=collection_id, file_path_abs="/b")
        metadata_resolver.bulk_update_metadata(
            session=session,
            sample_metadata=[
                (image_a.sample_id, {"weather": "sunny", "gps": GPSCoordinate(lat=1.0, lon=2.0)})
            ],
        )
        transport: MetadataTransport = LocalMetadataTransport()

        metadata = transport.get(sample_ids=[image_a.sample_id, image_b.sample_id])

        assert list(metadata) == [image_a.sample_id]
        assert metadata[image_a.sample_id]["weather"] == "sunny"
        gps = metadata[image_a.sample_id]["gps"]
        assert isinstance(gps, GPSCoordinate)
        assert gps.as_dict() == {"lat": 1.0, "lon": 2.0}

    def test_get__order_of_sample_ids(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image_a = create_image(session=session, collection_id=collection_id, file_path_abs="/a")
        image_b = create_image(session=session, collection_id=collection_id, file_path_abs="/b")
        metadata_resolver.bulk_update_metadata(
            session=session,
            sample_metadata=[
                (image_a.sample_id, {"name": "a"}),
                (image_b.sample_id, {"name": "b"}),
            ],
        )
        transport: MetadataTransport = LocalMetadataTransport()

        metadata = transport.get(sample_ids=[image_b.sample_id, image_a.sample_id])

        assert list(metadata) == [image_b.sample_id, image_a.sample_id]

    def test_query(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image_a = create_image(session=session, collection_id=collection_id, file_path_abs="/a")
        create_image(session=session, collection_id=collection_id, file_path_abs="/b")
        image_c = create_image(session=session, collection_id=collection_id, file_path_abs="/c")
        metadata_resolver.bulk_update_metadata(
            session=session,
            sample_metadata=[
                (image_a.sample_id, {"gps": GPSCoordinate(lat=1.0, lon=2.0)}),
                (image_c.sample_id, {"weather": "sunny"}),
            ],
        )
        transport: MetadataTransport = LocalMetadataTransport()
        request = SampleQueryRequest(
            sort=[
                SortKey(
                    field=FieldRef(table="image", name="file_name"), direction=SortDirection.desc
                )
            ],
            offset=1,
        )

        metadata = transport.query(collection_id=collection_id, request=request, limit=2)

        # The offset skips c, the limit keeps b and a, and b has no metadata.
        assert list(metadata) == [image_a.sample_id]
        gps = metadata[image_a.sample_id]["gps"]
        assert isinstance(gps, GPSCoordinate)
        assert gps.as_dict() == {"lat": 1.0, "lon": 2.0}

    def test_query__groups(self) -> None:
        session = db_manager.persistent_session()
        collection_id, group_ids = create_groups(session=session, count=1)
        metadata_resolver.bulk_update_metadata(
            session=session, sample_metadata=[(group_ids[0], {"weather": "sunny"})]
        )
        transport: MetadataTransport = LocalMetadataTransport()

        metadata = transport.query(
            collection_id=collection_id, request=SampleQueryRequest(), limit=None
        )

        assert metadata == {group_ids[0]: {"weather": "sunny"}}

    def test_query__unknown_collection(self) -> None:
        collection_id = uuid4()
        transport: MetadataTransport = LocalMetadataTransport()

        with pytest.raises(
            NotFoundError, match=rf"^Collection with ID {collection_id} not found\.$"
        ):
            transport.query(collection_id=collection_id, request=SampleQueryRequest(), limit=None)

    def test_update(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id)
        transport: MetadataTransport = LocalMetadataTransport()
        transport.update(sample_metadata=[(image.sample_id, {"weather": "sunny", "count": 1})])

        transport.update(sample_metadata=[(image.sample_id, {"weather": "cloudy"})])

        assert transport.get(sample_ids=[image.sample_id]) == {
            image.sample_id: {"weather": "cloudy", "count": 1}
        }

    def test_update__type_mismatch(self) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(session=session, collection_id=collection_id)
        transport: MetadataTransport = LocalMetadataTransport()
        transport.update(sample_metadata=[(image.sample_id, {"count": 1})])

        with pytest.raises(ValueError, match=r"Expected integer, got string"):
            transport.update(sample_metadata=[(image.sample_id, {"count": "one"})])
