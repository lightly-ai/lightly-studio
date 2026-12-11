from __future__ import annotations

import uuid

import pytest
import sqlalchemy
from pytest_mock import MockerFixture

from lightly_studio.database import db_manager
from lightly_studio.models.collection import CollectionCreate, SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import mcap_group_component_definition_resolver
from lightly_studio.transport.collection_transport import CollectionTransport
from lightly_studio.transport.local.local_collection_transport import LocalCollectionTransport


@pytest.mark.usefixtures("patch_collection")
class TestLocalCollectionTransport:
    def test_create(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()

        root = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )
        child = transport.create(
            collection=CollectionCreate(
                name="child",
                sample_type=SampleType.ANNOTATION,
                parent_collection_id=root.collection_id,
            )
        )

        assert root.name == "root"
        assert root.parent_collection_id is None
        assert child.parent_collection_id == root.collection_id
        assert child.dataset_id == root.dataset_id

    def test_create__duplicate_name(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        collection = CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        transport.create(collection=collection)

        with pytest.raises(ValueError, match=r"A dataset named 'root' already exists"):
            transport.create(collection=collection)

    def test_get_by_id(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        created = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )

        assert transport.get_by_id(collection_id=created.collection_id) == created
        assert transport.get_by_id(collection_id=uuid.uuid4()) is None

    def test_get_by_id__one_query_without_children(self, mocker: MockerFixture) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        root = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )
        transport.create(
            collection=CollectionCreate(
                name="child",
                sample_type=SampleType.ANNOTATION,
                parent_collection_id=root.collection_id,
            )
        )
        session = db_manager.persistent_session()
        session.expire_all()

        listener = mocker.Mock()
        engine = session.get_bind()
        sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
        try:
            fetched = transport.get_by_id(collection_id=root.collection_id)
        finally:
            sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

        assert listener.call_count == 1
        assert fetched is not None
        assert not hasattr(fetched, "children")

    def test_get_by_name(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        created = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )

        assert transport.get_by_name(name="root", parent_collection_id=None) == created
        assert transport.get_by_name(name="other", parent_collection_id=None) is None

    def test_get_by_name__one_query(self, mocker: MockerFixture) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        root = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )
        session = db_manager.persistent_session()
        session.expire_all()

        listener = mocker.Mock()
        engine = session.get_bind()
        sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
        try:
            fetched = transport.get_by_name(name="root", parent_collection_id=None)
        finally:
            sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

        assert listener.call_count == 1
        assert fetched == root

    def test_get_all_by_parent(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        root = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )
        transport.create(collection=CollectionCreate(name="other", sample_type=SampleType.IMAGE))
        child = transport.create(
            collection=CollectionCreate(
                name="child", sample_type=SampleType.IMAGE, parent_collection_id=root.collection_id
            )
        )

        roots = transport.get_all_by_parent(parent_collection_id=None, name=None)
        by_name = transport.get_all_by_parent(parent_collection_id=None, name="root")
        children = transport.get_all_by_parent(parent_collection_id=root.collection_id, name=None)

        assert [collection.name for collection in roots] == ["root", "other"]
        assert by_name == [root]
        assert children == [child]

    def test_get_or_create_child(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        root = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )

        child_id = transport.get_or_create_child(
            collection_id=root.collection_id, sample_type=SampleType.ANNOTATION, name="labels"
        )
        same_child_id = transport.get_or_create_child(
            collection_id=root.collection_id, sample_type=SampleType.ANNOTATION, name="labels"
        )

        assert same_child_id == child_id
        child = transport.get_by_id(collection_id=child_id)
        assert child is not None
        assert child.name == "labels"
        assert child.parent_collection_id == root.collection_id

    def test_create_group_components(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        group = transport.create(
            collection=CollectionCreate(name="group", sample_type=SampleType.GROUP)
        )

        components = transport.create_group_components(
            parent_collection_id=group.collection_id,
            components=[("front", SampleType.IMAGE), ("clip", SampleType.VIDEO)],
        )

        assert list(components) == ["front", "clip"]
        assert components["clip"].sample_type == SampleType.VIDEO
        assert components["clip"].parent_collection_id == group.collection_id

    def test_get_group_components(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        group = transport.create(
            collection=CollectionCreate(name="group", sample_type=SampleType.GROUP)
        )
        created = transport.create_group_components(
            parent_collection_id=group.collection_id, components=[("front", SampleType.IMAGE)]
        )

        components = transport.get_group_components(parent_collection_id=group.collection_id)

        assert components == created

    def test_get_group_components__not_a_group(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        root = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.IMAGE)
        )

        with pytest.raises(ValueError, match=r"collections of type GROUP"):
            transport.get_group_components(parent_collection_id=root.collection_id)

    def test_get_mcap_components(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        group = transport.create(
            collection=CollectionCreate(name="group", sample_type=SampleType.GROUP)
        )
        components = transport.create_group_components(
            parent_collection_id=group.collection_id, components=[("front", SampleType.MCAP)]
        )
        mcap_group_component_definition_resolver.create(
            session=db_manager.persistent_session(),
            collection_id=components["front"].collection_id,
            mcap_data_type=McapDataType.POINT_CLOUD,
        )

        found = transport.get_mcap_components(group_collection_id=group.collection_id)

        assert [(c.name, c.collection_id, c.mcap_data_type) for c in found] == [
            ("front", components["front"].collection_id, McapDataType.POINT_CLOUD)
        ]

    def test_get_mcap_components__not_found(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        missing_id = uuid.uuid4()

        with pytest.raises(ValueError, match=rf"Group collection with id '{missing_id}' does not"):
            transport.get_mcap_components(group_collection_id=missing_id)

    def test_get_mcap_components__not_a_group(self) -> None:
        transport: CollectionTransport = LocalCollectionTransport()
        root = transport.create(
            collection=CollectionCreate(name="root", sample_type=SampleType.MCAP)
        )

        with pytest.raises(ValueError, match=r"collections of type GROUP"):
            transport.get_mcap_components(group_collection_id=root.collection_id)
