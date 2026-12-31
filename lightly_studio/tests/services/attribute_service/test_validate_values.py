from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio.errors import InvalidAttributeValuesError
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueCreate,
)
from lightly_studio.services import attribute_service
from tests.helpers_resolvers import create_collection


def test_validate_values(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add_all([parked, visibility])
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add_all([yes, good])
    db_session.commit()

    attribute_service.validate_values(
        session=db_session,
        dataset_id=dataset.dataset_id,
        values=[
            AttributeValueCreate(
                attribute_id=parked.attribute_id, attribute_option_id=yes.attribute_option_id
            ),
            AttributeValueCreate(
                attribute_id=visibility.attribute_id, attribute_option_id=good.attribute_option_id
            ),
        ],
    )


def test_validate_values__option_of_other_attribute(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add_all([parked, visibility])
    db_session.commit()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    db_session.add(good)
    db_session.commit()

    with pytest.raises(InvalidAttributeValuesError, match="is not an option of attribute"):
        attribute_service.validate_values(
            session=db_session,
            dataset_id=dataset.dataset_id,
            values=[
                AttributeValueCreate(
                    attribute_id=visibility.attribute_id,
                    attribute_option_id=good.attribute_option_id,
                ),
                AttributeValueCreate(
                    attribute_id=parked.attribute_id, attribute_option_id=good.attribute_option_id
                ),
            ],
        )


def test_validate_values__attribute_of_other_dataset(db_session: Session) -> None:
    dataset = create_collection(session=db_session, collection_name="first")
    other_dataset = create_collection(session=db_session, collection_name="second")
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    parked = AttributeTable(dataset_id=other_dataset.dataset_id, name="parked")
    db_session.add_all([visibility, parked])
    db_session.commit()
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=0)
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add_all([good, yes])
    db_session.commit()

    with pytest.raises(InvalidAttributeValuesError, match="is not in the dataset"):
        attribute_service.validate_values(
            session=db_session,
            dataset_id=dataset.dataset_id,
            values=[
                AttributeValueCreate(
                    attribute_id=visibility.attribute_id,
                    attribute_option_id=good.attribute_option_id,
                ),
                AttributeValueCreate(
                    attribute_id=parked.attribute_id, attribute_option_id=yes.attribute_option_id
                ),
            ],
        )


def test_validate_values__two_values_for_one_attribute(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    no = AttributeOptionTable(attribute_id=parked.attribute_id, name="no", position=1)
    db_session.add_all([yes, no])
    db_session.commit()

    with pytest.raises(InvalidAttributeValuesError, match="only one value for each attribute"):
        attribute_service.validate_values(
            session=db_session,
            dataset_id=dataset.dataset_id,
            values=[
                AttributeValueCreate(
                    attribute_id=parked.attribute_id, attribute_option_id=yes.attribute_option_id
                ),
                AttributeValueCreate(
                    attribute_id=parked.attribute_id, attribute_option_id=no.attribute_option_id
                ),
            ],
        )


def test_validate_values_of_annotations__same_attribute_on_two_annotations(
    db_session: Session,
) -> None:
    dataset = create_collection(session=db_session)
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    value = AttributeValueCreate(
        attribute_id=parked.attribute_id, attribute_option_id=yes.attribute_option_id
    )

    attribute_service.validate_values_of_annotations(
        session=db_session, dataset_id=dataset.dataset_id, values_by_annotation=[[value], [value]]
    )


def test_validate_values_of_annotations__two_values_on_one_annotation(
    db_session: Session,
) -> None:
    dataset = create_collection(session=db_session)
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    value = AttributeValueCreate(
        attribute_id=parked.attribute_id, attribute_option_id=yes.attribute_option_id
    )

    with pytest.raises(InvalidAttributeValuesError, match="only one value for each attribute"):
        attribute_service.validate_values_of_annotations(
            session=db_session,
            dataset_id=dataset.dataset_id,
            values_by_annotation=[[value], [value, value]],
        )
