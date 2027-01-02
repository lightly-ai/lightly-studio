from __future__ import annotations

import contextlib
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.errors import InvalidAttributeDefinitionError
from lightly_studio.models.annotation_label import AnnotationLabelTable
from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeDefinition,
    AttributeOptionTable,
    AttributeTable,
    AttributeWithOptions,
)
from lightly_studio.resolvers import attribute_resolver, dataset_resolver
from lightly_studio.services import attribute_service
from lightly_studio.services.attribute_service.add_attributes import _ADD_LOCK
from tests.helpers_resolvers import create_collection


def test_add_attributes(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id

    added = attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[
            AttributeDefinition(name="visibility", option_names=["poor", "good"]),
            AttributeDefinition(name="parked", option_names=["yes", "no"]),
        ],
    )

    assert added.created == [
        AttributeDefinition(name="visibility", option_names=["poor", "good"]),
        AttributeDefinition(name="parked", option_names=["yes", "no"]),
    ]
    # The rollback removes what the call did not commit.
    db_session.rollback()
    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("visibility", ["poor", "good"]), ("parked", ["yes", "no"])]


def test_add_attributes__no_definitions(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id

    added = attribute_service.add_attributes(
        session=db_session, dataset_id=dataset_id, definitions=[]
    )

    assert added.created == []


def test_add_attributes__same_name_in_other_dataset(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    other_dataset_id = create_collection(session=db_session).dataset_id
    attribute_service.add_attributes(
        session=db_session,
        dataset_id=other_dataset_id,
        definitions=[AttributeDefinition(name="parked", option_names=["yes"])],
    )

    added = attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="parked", option_names=["no"])],
    )

    assert added.created == [AttributeDefinition(name="parked", option_names=["no"])]
    other_attributes = attribute_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=other_dataset_id
    )
    assert [option.name for option in other_attributes[0].options] == ["yes"]


@pytest.mark.parametrize(
    ("listed_options", "expected_options", "expected_updated_count"),
    [
        (["poor", "fair", "good"], ["poor", "good", "fair"], 1),
        (["good"], ["poor", "good"], 0),
        (["Poor"], ["poor", "good"], 0),
        (["good", "poor"], ["poor", "good"], 0),
        (["full", "fair"], ["poor", "good", "full", "fair"], 1),
    ],
)
def test_add_attributes__existing_attribute(
    db_session: Session,
    listed_options: list[str],
    expected_options: list[str],
    expected_updated_count: int,
) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="visibility", option_names=["poor", "good"])],
    )

    added = attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="Visibility", option_names=listed_options)],
    )

    assert added == AddedAttributes(created=[], updated_count=expected_updated_count)
    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("visibility", expected_options)]


def test_add_attributes__existing_names_in_other_case(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="Visibility", option_names=["Poor"])],
    )

    added = attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="visibility", option_names=["poor", "good"])],
    )

    assert added.created == []
    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("Visibility", ["Poor", "good"])]


def test_add_attributes__new_options_of_two_attributes(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[
            AttributeDefinition(name="visibility", option_names=["poor"]),
            AttributeDefinition(name="parked", option_names=["yes"]),
        ],
    )

    added = attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[
            AttributeDefinition(name="visibility", option_names=["good"]),
            AttributeDefinition(name="parked", option_names=["no"]),
        ],
    )

    assert added.created == []
    assert added.updated_count == 2
    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("visibility", ["poor", "good"]), ("parked", ["yes", "no"])]


def test_add_attributes__spaces_around_names(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id

    added = attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name=" parked ", option_names=[" yes", "not sure\n"])],
    )

    assert added.created == [AttributeDefinition(name="parked", option_names=["yes", "not sure"])]
    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("parked", ["yes", "not sure"])]


@pytest.mark.parametrize(
    ("definition", "message"),
    [
        (
            AttributeDefinition(name="", option_names=["yes"]),
            "An attribute name must not be empty",
        ),
        (
            AttributeDefinition(name="  ", option_names=["yes"]),
            "An attribute name must not be empty",
        ),
        (
            AttributeDefinition(name="PARKED ", option_names=["yes"]),
            "The attribute 'PARKED' is in the list more than once",
        ),
        (
            AttributeDefinition(name="visibility", option_names=[]),
            "The attribute 'visibility' must have at least one option",
        ),
        (
            AttributeDefinition(name="visibility", option_names=["poor", " "]),
            "The attribute 'visibility' has an empty option name",
        ),
        (
            AttributeDefinition(name="visibility", option_names=["poor", "Poor "]),
            "The attribute 'visibility' has the option 'Poor' more than once",
        ),
        (
            AttributeDefinition(
                name="visibility", option_names=[str(number) for number in range(1001)]
            ),
            "The attribute 'visibility' can have at most 1000 options",
        ),
    ],
)
def test_add_attributes__invalid_definition(
    db_session: Session, definition: AttributeDefinition, message: str
) -> None:
    dataset_id = create_collection(session=db_session).dataset_id

    with pytest.raises(InvalidAttributeDefinitionError, match=message):
        attribute_service.add_attributes(
            session=db_session,
            dataset_id=dataset_id,
            definitions=[
                AttributeDefinition(name="parked", option_names=["yes", "no"]),
                definition,
            ],
        )

    assert attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id) == []


def test_add_attributes__max_options(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[
            AttributeDefinition(name="lane", option_names=[str(number) for number in range(999)])
        ],
    )

    attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="lane", option_names=["0", "last"])],
    )
    with pytest.raises(
        InvalidAttributeDefinitionError, match="'lane' can have at most 1000 options"
    ):
        attribute_service.add_attributes(
            session=db_session,
            dataset_id=dataset_id,
            definitions=[
                AttributeDefinition(name="parked", option_names=["yes"]),
                AttributeDefinition(name="lane", option_names=["one too many"]),
            ],
        )

    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [attribute.name for attribute in attributes] == ["lane"]
    assert len(attributes[0].options) == 1000
    assert attributes[0].options[-1].name == "last"


def test_add_attributes__write_fails(db_session: Session, mocker: MockerFixture) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    visibility = AttributeTable(dataset_id=dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    db_session.add(
        AttributeOptionTable(attribute_id=visibility.attribute_id, name="poor", position=0)
    )
    db_session.commit()
    mocker.patch.object(
        attribute_resolver,
        "add_options",
        side_effect=OperationalError(
            statement="INSERT", params=None, orig=Exception("disk is full")
        ),
    )

    with pytest.raises(OperationalError, match="disk is full"):
        attribute_service.add_attributes(
            session=db_session,
            dataset_id=dataset_id,
            definitions=[
                AttributeDefinition(name="parked", option_names=["yes", "no"]),
                AttributeDefinition(name="visibility", option_names=["poor", "good"]),
            ],
        )

    # A later commit on the session must not write a part of the failed call.
    db_session.commit()
    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("visibility", ["poor"])]


def test_add_attributes__keyboard_interrupt(db_session: Session, mocker: MockerFixture) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    attribute_service.add_attributes(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="visibility", option_names=["poor"])],
    )
    # The service creates new attributes before it adds options to existing attributes.
    mocker.patch.object(attribute_resolver, "add_options", side_effect=KeyboardInterrupt)

    with pytest.raises(KeyboardInterrupt):
        attribute_service.add_attributes(
            session=db_session,
            dataset_id=dataset_id,
            definitions=[
                AttributeDefinition(name="parked", option_names=["yes", "no"]),
                AttributeDefinition(name="visibility", option_names=["poor", "good"]),
            ],
        )

    # A later commit on the session must not write a part of the interrupted call.
    db_session.commit()
    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("visibility", ["poor"])]


def test_add_attributes__concurrent_calls(
    postgres_url: str | None, db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    # The engine of `db_session` has one connection, and this test needs two.
    db_session.close()
    engine = DatabaseEngine(engine_url=postgres_url or f"duckdb:///{tmp_path / 'test.duckdb'}")
    with engine.session() as session:
        dataset_id = create_collection(session=session).dataset_id
    both_have_started = threading.Barrier(parties=2)
    both_have_read = threading.Barrier(parties=2)
    get_all_by_dataset_id = attribute_resolver.get_all_by_dataset_id

    def _get_all_and_wait(session: Session, dataset_id: UUID) -> list[AttributeWithOptions]:
        attributes = get_all_by_dataset_id(session=session, dataset_id=dataset_id)
        # With a lock, the other call cannot read now, so the wait ends with the timeout.
        with contextlib.suppress(threading.BrokenBarrierError):
            both_have_read.wait(timeout=1)
        return attributes

    mocker.patch.object(attribute_resolver, "get_all_by_dataset_id", _get_all_and_wait)

    def _add(name: str, option_name: str) -> AddedAttributes:
        with engine.session() as session:
            # A route reads the dataset first, which starts the transaction.
            dataset_resolver.get_by_id(session=session, dataset_id=dataset_id)
            both_have_started.wait(timeout=10)
            return attribute_service.add_attributes(
                session=session,
                dataset_id=dataset_id,
                definitions=[AttributeDefinition(name=name, option_names=[option_name])],
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(_add, "parked", "yes")
        second = executor.submit(_add, "Parked", "no")
        created = first.result().created + second.result().created

    with engine.session() as session:
        attributes = get_all_by_dataset_id(session=session, dataset_id=dataset_id)
    engine.close()
    assert len(created) == 1
    assert len(attributes) == 1
    assert {option.name for option in attributes[0].options} == {"yes", "no"}


@pytest.mark.postgres_only
def test_add_attributes__dataset_locked_by_other_process(
    postgres_url: str | None, db_session: Session
) -> None:
    # The engine of `db_session` has one connection, and this test needs two.
    db_session.close()
    engine = DatabaseEngine(engine_url=postgres_url)
    with engine.session() as session:
        dataset_id = create_collection(session=session).dataset_id
        attribute_service.add_attributes(
            session=session,
            dataset_id=dataset_id,
            definitions=[AttributeDefinition(name="parked", option_names=["yes"])],
        )

    with engine.session() as other_process_session, engine.session() as session:
        dataset_resolver.lock_for_update(session=other_process_session, dataset_id=dataset_id)
        session.execute(text("SET lock_timeout = '100ms'"))
        # The attribute exists, so the call inserts no row that references the dataset. Only the
        # lock on the dataset row can wait.
        with pytest.raises(OperationalError, match="lock timeout"):
            attribute_service.add_attributes(
                session=session,
                dataset_id=dataset_id,
                definitions=[AttributeDefinition(name="parked", option_names=["no"])],
            )
    engine.close()


@pytest.mark.postgres_only
def test_add_attributes__uncommitted_insert_in_dataset(
    postgres_url: str | None, db_session: Session
) -> None:
    # The engine of `db_session` has one connection, and this test needs two.
    db_session.close()
    engine = DatabaseEngine(engine_url=postgres_url)
    with engine.session() as session:
        dataset_id = create_collection(session=session).dataset_id

    with engine.session() as other_session, engine.session() as session:
        other_session.add(AnnotationLabelTable(dataset_id=dataset_id, annotation_label_name="car"))
        other_session.flush()
        session.execute(text("SET lock_timeout = '100ms'"))
        added = attribute_service.add_attributes(
            session=session,
            dataset_id=dataset_id,
            definitions=[AttributeDefinition(name="parked", option_names=["yes"])],
        )
    engine.close()

    assert added.created == [AttributeDefinition(name="parked", option_names=["yes"])]


@pytest.mark.postgres_only
def test_add_attributes__caller_holds_dataset_lock(
    postgres_url: str | None, db_session: Session
) -> None:
    # The engine of `db_session` has one connection, and this test needs two.
    db_session.close()
    engine = DatabaseEngine(engine_url=postgres_url)
    with engine.session() as session:
        dataset_id = create_collection(session=session).dataset_id

    def _add_with_dataset_lock() -> AddedAttributes:
        with engine.session() as session:
            dataset_resolver.lock_for_update(session=session, dataset_id=dataset_id)
            caller_has_lock.set()
            return attribute_service.add_attributes(
                session=session,
                dataset_id=dataset_id,
                definitions=[AttributeDefinition(name="parked", option_names=["yes"])],
            )

    caller_has_lock = threading.Event()
    with ThreadPoolExecutor(max_workers=1) as executor:
        # This block does the steps of another call, which has the process lock.
        with _ADD_LOCK, engine.session() as other_session:
            future = executor.submit(_add_with_dataset_lock)
            assert caller_has_lock.wait(timeout=10)
            # The caller must release the row while it waits for the process lock. If not, the
            # timeout ends the deadlock.
            other_session.execute(text("SET lock_timeout = '3s'"))
            dataset_resolver.lock_for_update(session=other_session, dataset_id=dataset_id)
        added = future.result(timeout=10)
    engine.close()

    assert added.created == [AttributeDefinition(name="parked", option_names=["yes"])]
