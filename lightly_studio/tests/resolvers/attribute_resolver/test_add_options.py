from __future__ import annotations

from sqlmodel import Session, col, select

from lightly_studio.models.attribute import AttributeOptionTable, AttributeTable
from lightly_studio.resolvers import attribute_resolver
from tests.helpers_resolvers import create_collection


def test_add_options(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    visibility = AttributeTable(dataset_id=dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    # Position 0 is free, so the number of options is not the next position.
    db_session.add(
        AttributeOptionTable(attribute_id=visibility.attribute_id, name="poor", position=1)
    )
    db_session.commit()

    attribute_resolver.add_options(
        session=db_session, attribute_id=visibility.attribute_id, option_names=["good", "fair"]
    )

    options = db_session.exec(
        select(AttributeOptionTable).order_by(col(AttributeOptionTable.position))
    ).all()
    assert [(option.name, option.position) for option in options] == [
        ("poor", 1),
        ("good", 2),
        ("fair", 3),
    ]


def test_add_options__no_options(db_session: Session) -> None:
    dataset_id = create_collection(session=db_session).dataset_id
    parked = AttributeTable(dataset_id=dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()

    attribute_resolver.add_options(
        session=db_session, attribute_id=parked.attribute_id, option_names=["yes"]
    )

    options = db_session.exec(select(AttributeOptionTable)).all()
    assert [(option.name, option.position) for option in options] == [("yes", 0)]
