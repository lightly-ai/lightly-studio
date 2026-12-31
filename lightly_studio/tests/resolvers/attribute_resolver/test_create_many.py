from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.attribute import AttributeDefinition
from lightly_studio.resolvers import attribute_resolver
from tests.helpers_resolvers import create_collection


def test_create_many(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id

    attribute_resolver.create_many(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[
            AttributeDefinition(name="visibility", option_names=["poor", "good"]),
            AttributeDefinition(name="parked", option_names=["yes", "no"]),
        ],
    )

    attributes = attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id)
    assert [
        (attribute.name, [option.name for option in attribute.options]) for attribute in attributes
    ] == [("visibility", ["poor", "good"]), ("parked", ["yes", "no"])]


def test_create_many__rollback(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id

    attribute_resolver.create_many(
        session=db_session,
        dataset_id=dataset_id,
        definitions=[AttributeDefinition(name="parked", option_names=["yes", "no"])],
    )
    db_session.rollback()

    assert attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset_id) == []
