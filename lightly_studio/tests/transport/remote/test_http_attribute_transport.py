from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.models.attribute import AttributeDefinition
from lightly_studio.transport.attribute_transport import AttributeTransport
from lightly_studio.transport.remote.http_attribute_transport import HttpAttributeTransport
from tests.helpers_resolvers import create_collection

MISSING_ID = UUID("00000000-0000-0000-0000-000000000001")


class TestHttpAttributeTransport:
    def test_add(self, test_client: TestClient, db_session: Session) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        transport: AttributeTransport = HttpAttributeTransport(client=test_client)
        transport.add(
            dataset_id=dataset_id,
            definitions=[AttributeDefinition(name="visibility", option_names=["poor"])],
        )

        added = transport.add(
            dataset_id=dataset_id,
            definitions=[
                AttributeDefinition(name="parked", option_names=["yes", "no"]),
                AttributeDefinition(name="visibility", option_names=["good"]),
            ],
        )

        assert added.created == [AttributeDefinition(name="parked", option_names=["yes", "no"])]
        assert added.updated_count == 1

    def test_add__not_valid(self, test_client: TestClient, db_session: Session) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        transport: AttributeTransport = HttpAttributeTransport(client=test_client)

        with pytest.raises(
            ValueError, match=r"^The attribute 'visibility' must have at least one option\.$"
        ):
            transport.add(
                dataset_id=dataset_id,
                definitions=[
                    AttributeDefinition(name="parked", option_names=["yes", "no"]),
                    AttributeDefinition(name="visibility", option_names=[]),
                ],
            )

        assert transport.get_all(dataset_id=dataset_id) == []

    def test_add__dataset_not_found(self, test_client: TestClient) -> None:
        transport: AttributeTransport = HttpAttributeTransport(client=test_client)

        with pytest.raises(NotFoundError, match=f"Dataset with ID {MISSING_ID} not found"):
            transport.add(
                dataset_id=MISSING_ID,
                definitions=[AttributeDefinition(name="parked", option_names=["yes", "no"])],
            )

    def test_get_all(self, test_client: TestClient, db_session: Session) -> None:
        dataset_id = create_collection(session=db_session).dataset_id
        transport: AttributeTransport = HttpAttributeTransport(client=test_client)
        transport.add(
            dataset_id=dataset_id,
            definitions=[AttributeDefinition(name="visibility", option_names=["poor", "good"])],
        )

        (visibility,) = transport.get_all(dataset_id=dataset_id)

        assert visibility.name == "visibility"
        assert [option.name for option in visibility.options] == ["poor", "good"]

    def test_get_all__dataset_not_found(self, test_client: TestClient) -> None:
        transport: AttributeTransport = HttpAttributeTransport(client=test_client)

        with pytest.raises(NotFoundError, match=f"Dataset with ID {MISSING_ID} not found"):
            transport.get_all(dataset_id=MISSING_ID)
