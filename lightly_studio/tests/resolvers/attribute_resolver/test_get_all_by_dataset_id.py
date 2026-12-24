from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeOptionView,
    AttributeTable,
    AttributeWithOptions,
)
from lightly_studio.resolvers import attribute_resolver
from tests.helpers_resolvers import create_collection


def test_get_all_by_dataset_id(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    other_dataset = create_collection(session=db_session)
    parked = AttributeTable(
        dataset_id=dataset.dataset_id,
        name="parked",
        created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )
    visibility = AttributeTable(
        dataset_id=dataset.dataset_id,
        name="visibility",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    db_session.add_all(
        [parked, visibility, AttributeTable(dataset_id=other_dataset.dataset_id, name="parked")]
    )
    db_session.commit()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    db_session.add_all([good, fair])
    db_session.commit()

    assert attribute_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=dataset.dataset_id
    ) == [
        AttributeWithOptions(
            attribute_id=visibility.attribute_id,
            name="visibility",
            options=[
                AttributeOptionView(attribute_option_id=fair.attribute_option_id, name="fair"),
                AttributeOptionView(attribute_option_id=good.attribute_option_id, name="good"),
            ],
        ),
        AttributeWithOptions(attribute_id=parked.attribute_id, name="parked", options=[]),
    ]


def test_get_all_by_dataset_id__same_creation_time(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.add(
        AttributeTable(
            attribute_id=UUID("00000000-0000-0000-0000-000000000001"),
            dataset_id=dataset.dataset_id,
            name="visibility",
            created_at=created_at,
        )
    )
    db_session.commit()
    db_session.add(
        AttributeTable(
            attribute_id=UUID("00000000-0000-0000-0000-000000000002"),
            dataset_id=dataset.dataset_id,
            name="parked",
            created_at=created_at,
        )
    )
    db_session.commit()

    attributes = attribute_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=dataset.dataset_id
    )

    assert [attribute.name for attribute in attributes] == ["parked", "visibility"]


def test_get_all_by_dataset_id__same_option_position(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    db_session.add(
        AttributeOptionTable(
            attribute_option_id=UUID("00000000-0000-0000-0000-000000000001"),
            attribute_id=visibility.attribute_id,
            name="good",
            position=0,
        )
    )
    db_session.commit()
    db_session.add(
        AttributeOptionTable(
            attribute_option_id=UUID("00000000-0000-0000-0000-000000000002"),
            attribute_id=visibility.attribute_id,
            name="fair",
            position=0,
        )
    )
    db_session.commit()

    [attribute] = attribute_resolver.get_all_by_dataset_id(
        session=db_session, dataset_id=dataset.dataset_id
    )

    assert [option.name for option in attribute.options] == ["fair", "good"]


def test_get_all_by_dataset_id__no_attributes(db_session: Session) -> None:
    dataset = create_collection(session=db_session)

    assert (
        attribute_resolver.get_all_by_dataset_id(session=db_session, dataset_id=dataset.dataset_id)
        == []
    )
