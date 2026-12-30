from __future__ import annotations

import pytest

from lightly_studio.database import db_manager
from lightly_studio.models.attribute import AttributeDefinition, AttributeTable
from lightly_studio.transport.attribute_transport import AttributeTransport
from lightly_studio.transport.local.local_attribute_transport import LocalAttributeTransport
from tests.helpers_resolvers import create_collection


@pytest.mark.usefixtures("patch_collection")
class TestLocalAttributeTransport:
    def test_add(self) -> None:
        dataset_id = create_collection(session=db_manager.persistent_session()).dataset_id
        transport: AttributeTransport = LocalAttributeTransport()

        added = transport.add(
            dataset_id=dataset_id,
            definitions=[AttributeDefinition(name="parked", option_names=["yes", "no"])],
        )

        assert added.created == [AttributeDefinition(name="parked", option_names=["yes", "no"])]
        assert [attribute.name for attribute in transport.get_all(dataset_id=dataset_id)] == [
            "parked"
        ]

    def test_get_all(self) -> None:
        session = db_manager.persistent_session()
        dataset_id = create_collection(session=session).dataset_id
        session.add(AttributeTable(dataset_id=dataset_id, name="visibility"))
        session.commit()
        transport: AttributeTransport = LocalAttributeTransport()

        attributes = transport.get_all(dataset_id=dataset_id)

        assert [attribute.name for attribute in attributes] == ["visibility"]
