from __future__ import annotations

import uuid

import pytest
from pytest_mock import MockerFixture
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from lightly_studio.models.collection import CollectionCreate, SampleType
from lightly_studio.resolvers import collection_resolver
from tests.helpers_resolvers import create_collection


def test_update(db_session: Session) -> None:
    collection = create_collection(session=db_session, collection_name="old")
    previous_updated_at = collection.updated_at

    updated = collection_resolver.update(
        session=db_session,
        collection_id=collection.collection_id,
        collection_input=CollectionCreate(name="new", sample_type=SampleType.IMAGE),
    )

    assert updated.collection_id == collection.collection_id
    assert updated.name == "new"
    assert updated.updated_at > previous_updated_at
    assert (
        collection_resolver.get_by_name(session=db_session, name="new", parent_collection_id=None)
        == collection.collection_id
    )


def test_update__same_name(db_session: Session) -> None:
    collection = create_collection(session=db_session, collection_name="ds1")

    updated = collection_resolver.update(
        session=db_session,
        collection_id=collection.collection_id,
        collection_input=CollectionCreate(name="ds1", sample_type=SampleType.IMAGE),
    )

    assert updated.name == "ds1"


def test_update__unknown_collection(db_session: Session) -> None:
    collection_id = uuid.uuid4()

    with pytest.raises(ValueError, match=rf"collection ID was not found '{collection_id}'"):
        collection_resolver.update(
            session=db_session,
            collection_id=collection_id,
            collection_input=CollectionCreate(name="ds1", sample_type=SampleType.IMAGE),
        )


def test_update__duplicate_name(db_session: Session) -> None:
    create_collection(session=db_session, collection_name="ds1")
    ds2 = create_collection(session=db_session, collection_name="ds2")

    with pytest.raises(ValueError, match=r"A collection named 'ds1' already exists."):
        collection_resolver.update(
            session=db_session,
            collection_id=ds2.collection_id,
            collection_input=CollectionCreate(name="ds1", sample_type=SampleType.IMAGE),
        )
    assert ds2.name == "ds2"


def test_update__concurrent_duplicate_name_rolls_back(
    db_session: Session, mocker: MockerFixture
) -> None:
    root_id = create_collection(session=db_session).collection_id
    create_collection(session=db_session, collection_name="a", parent_collection_id=root_id)
    child_b = create_collection(
        session=db_session, collection_name="b", parent_collection_id=root_id
    )
    # A concurrent rename is invisible to the name check, only the unique constraint sees it.
    mocker.patch(
        "lightly_studio.resolvers.collection_resolver.update.get_by_name", return_value=None
    )

    with pytest.raises(IntegrityError):
        collection_resolver.update(
            session=db_session,
            collection_id=child_b.collection_id,
            collection_input=CollectionCreate(name="a", sample_type=SampleType.ANNOTATION),
        )

    # The rollback restores the old name and keeps the session usable.
    child_b_after = collection_resolver.get_by_id(
        session=db_session, collection_id=child_b.collection_id
    )
    assert child_b_after is not None
    assert child_b_after.name == "b"
