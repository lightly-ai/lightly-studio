from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from pytest_mock import MockerFixture

from lightly_studio.database import db_manager
from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeDefinition,
    AttributeTable,
)
from lightly_studio.resolvers import attribute_resolver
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

    def test_add__request_during_failed_call(
        self, postgres_url: str | None, tmp_path: Path, mocker: MockerFixture
    ) -> None:
        # The engine of `patch_collection` has one connection, and this test needs two.
        engine = DatabaseEngine(engine_url=postgres_url or f"duckdb:///{tmp_path / 'test.duckdb'}")
        mocker.patch.object(db_manager, "get_engine", return_value=engine)
        dataset_id = create_collection(session=db_manager.persistent_session()).dataset_id
        transport: AttributeTransport = LocalAttributeTransport()
        transport.add(
            dataset_id=dataset_id,
            definitions=[AttributeDefinition(name="visibility", option_names=["poor"])],
        )

        def _serve_request_and_fail(**_: Any) -> None:
            # The session of a request commits the persistent session when it opens and closes.
            with db_manager.session():
                pass
            raise RuntimeError("disk is full")

        mocker.patch.object(attribute_resolver, "add_options", _serve_request_and_fail)

        with pytest.raises(RuntimeError, match="disk is full"):
            transport.add(
                dataset_id=dataset_id,
                definitions=[
                    AttributeDefinition(name="parked", option_names=["yes", "no"]),
                    AttributeDefinition(name="visibility", option_names=["poor", "good"]),
                ],
            )

        attributes = transport.get_all(dataset_id=dataset_id)
        engine.close()
        assert [attribute.name for attribute in attributes] == ["visibility"]

    def test_add__concurrent_calls(
        self, postgres_url: str | None, tmp_path: Path, mocker: MockerFixture
    ) -> None:
        # The engine of `patch_collection` has one connection, and this test needs more.
        engine = DatabaseEngine(engine_url=postgres_url or f"duckdb:///{tmp_path / 'test.duckdb'}")
        mocker.patch.object(db_manager, "get_engine", return_value=engine)
        dataset_id = create_collection(session=db_manager.persistent_session()).dataset_id
        transport: AttributeTransport = LocalAttributeTransport()
        both_have_started = threading.Barrier(parties=2)

        def _add(name: str) -> AddedAttributes:
            both_have_started.wait(timeout=10)
            return transport.add(
                dataset_id=dataset_id,
                definitions=[AttributeDefinition(name=name, option_names=["yes", "no"])],
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(_add, "parked")
            second = executor.submit(_add, "occluded")
            first.result()
            second.result()

        attributes = transport.get_all(dataset_id=dataset_id)
        engine.close()
        assert {attribute.name for attribute in attributes} == {"parked", "occluded"}

    def test_get_all(self) -> None:
        session = db_manager.persistent_session()
        dataset_id = create_collection(session=session).dataset_id
        session.add(AttributeTable(dataset_id=dataset_id, name="visibility"))
        session.commit()
        transport: AttributeTransport = LocalAttributeTransport()

        attributes = transport.get_all(dataset_id=dataset_id)

        assert [attribute.name for attribute in attributes] == ["visibility"]
