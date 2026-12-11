from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.models.collection import CollectionCreate, SampleType
from lightly_studio.models.mcap_group_component_definition import (
    McapComponentView,
    McapDataType,
)
from lightly_studio.resolvers import collection_resolver, mcap_group_component_definition_resolver
from lightly_studio.transport.collection_transport import CollectionTransport
from lightly_studio.transport.remote.http_collection_transport import HttpCollectionTransport
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection


class TestHttpCollectionTransport:
    def test_create(self, test_client: TestClient, db_session: Session) -> None:
        root = create_collection(session=db_session, collection_name="root")
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        created = transport.create(
            collection=CollectionCreate(
                name="child", sample_type=SampleType.VIDEO, parent_collection_id=root.collection_id
            )
        )

        assert (created.name, created.sample_type) == ("child", SampleType.VIDEO)
        assert (created.parent_collection_id, created.dataset_id) == (
            root.collection_id,
            root.dataset_id,
        )
        assert transport.get_by_id(collection_id=created.collection_id) == created

    def test_create__duplicate_name(self, test_client: TestClient, db_session: Session) -> None:
        create_collection(session=db_session, collection_name="root")
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        with pytest.raises(ValueError, match="A dataset named 'root' already exists"):
            transport.create(collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE))

    def test_get_by_id(self, test_client: TestClient, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="root")
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)
        missing_id = UUID("00000000-0000-0000-0000-000000000001")

        found = transport.get_by_id(collection_id=collection.collection_id)

        assert found is not None
        assert found.name == "root"
        assert transport.get_by_id(collection_id=missing_id) is None

    def test_get_by_name(self, test_client: TestClient, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="root")
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        found = transport.get_by_name(name="root", parent_collection_id=None)

        assert found is not None
        assert found.collection_id == collection.collection_id
        assert transport.get_by_name(name="other", parent_collection_id=None) is None

    def test_get_all_by_parent(self, test_client: TestClient, db_session: Session) -> None:
        root = create_collection(session=db_session, collection_name="root")
        create_collection(
            session=db_session, collection_name="child", parent_collection_id=root.collection_id
        )
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        children = transport.get_all_by_parent(parent_collection_id=root.collection_id, name=None)

        assert [c.name for c in children] == ["child"]

    def test_get_or_create_child(self, test_client: TestClient, db_session: Session) -> None:
        root = create_collection(session=db_session, collection_name="root")
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        child_id = transport.get_or_create_child(
            collection_id=root.collection_id, sample_type=SampleType.ANNOTATION, name="labels"
        )
        same_child_id = transport.get_or_create_child(
            collection_id=root.collection_id, sample_type=SampleType.ANNOTATION, name="labels"
        )

        assert same_child_id == child_id
        child = transport.get_by_id(collection_id=child_id)
        assert child is not None
        assert (child.name, child.sample_type, child.parent_collection_id) == (
            "labels",
            SampleType.ANNOTATION,
            root.collection_id,
        )

    def test_get_or_create_child__existing_without_create_permission(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        root = create_collection(session=db_session, collection_name="root")
        frames = create_collection(
            session=db_session,
            collection_name="video_frame",
            sample_type=SampleType.VIDEO_FRAME,
            parent_collection_id=root.collection_id,
        )
        app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        child_id = transport.get_or_create_child(
            collection_id=root.collection_id, sample_type=SampleType.VIDEO_FRAME, name=None
        )

        assert child_id == frames.collection_id

    def test_get_or_create_child__unknown_parent(self, test_client: TestClient) -> None:
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        with pytest.raises(ValueError, match="not found"):
            transport.get_or_create_child(
                collection_id=UUID("00000000-0000-0000-0000-000000000001"),
                sample_type=SampleType.VIDEO_FRAME,
                name=None,
            )

    def test_create_group_components(self, test_client: TestClient, db_session: Session) -> None:
        group = create_collection(
            session=db_session, collection_name="group", sample_type=SampleType.GROUP
        )
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        components = transport.create_group_components(
            parent_collection_id=group.collection_id,
            components=[("vid", SampleType.VIDEO), ("img", SampleType.IMAGE)],
        )

        assert list(components) == ["vid", "img"]
        assert components["vid"].sample_type == SampleType.VIDEO
        assert components["img"].parent_collection_id == group.collection_id

    def test_create_group_components__not_group(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        root = create_collection(session=db_session, collection_name="root")
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        with pytest.raises(ValueError, match="Can only create group components"):
            transport.create_group_components(
                parent_collection_id=root.collection_id, components=[("img", SampleType.IMAGE)]
            )

    def test_get_group_components(self, test_client: TestClient, db_session: Session) -> None:
        group = create_collection(session=db_session, sample_type=SampleType.GROUP)
        components = collection_resolver.create_group_components(
            session=db_session,
            parent_collection_id=group.collection_id,
            components=[("front", SampleType.IMAGE), ("back", SampleType.VIDEO)],
        )
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        found = transport.get_group_components(parent_collection_id=group.collection_id)

        assert {name: (c.collection_id, c.sample_type) for name, c in found.items()} == {
            "front": (components["front"].collection_id, SampleType.IMAGE),
            "back": (components["back"].collection_id, SampleType.VIDEO),
        }

    def test_get_group_components__not_found(self, test_client: TestClient) -> None:
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        with pytest.raises(ValueError, match="does not exist"):
            transport.get_group_components(
                parent_collection_id=UUID("00000000-0000-0000-0000-000000000001")
            )

    def test_get_group_components__not_group(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.IMAGE)
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        with pytest.raises(ValueError, match="collections of type GROUP"):
            transport.get_group_components(parent_collection_id=collection.collection_id)

    def test_get_mcap_components(self, test_client: TestClient, db_session: Session) -> None:
        group = create_collection(session=db_session, sample_type=SampleType.GROUP)
        components = collection_resolver.create_group_components(
            session=db_session,
            parent_collection_id=group.collection_id,
            components=[("front", SampleType.MCAP)],
        )
        mcap_group_component_definition_resolver.create(
            session=db_session,
            collection_id=components["front"].collection_id,
            mcap_data_type=McapDataType.VIDEO_FRAME,
            channel_id=7,
        )
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        found = transport.get_mcap_components(group_collection_id=group.collection_id)

        assert found == [
            McapComponentView(
                name="front",
                collection_id=components["front"].collection_id,
                mcap_data_type=McapDataType.VIDEO_FRAME,
                channel_id=7,
                frame_id=None,
            )
        ]

    def test_get_mcap_components__not_found(self, test_client: TestClient) -> None:
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        with pytest.raises(ValueError, match="does not exist"):
            transport.get_mcap_components(
                group_collection_id=UUID("00000000-0000-0000-0000-000000000001")
            )

    def test_get_mcap_components__not_group(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.MCAP)
        transport: CollectionTransport = HttpCollectionTransport(client=test_client)

        with pytest.raises(ValueError, match="collections of type GROUP"):
            transport.get_mcap_components(group_collection_id=collection.collection_id)
