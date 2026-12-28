"""Validate attribute values before they are stored."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import InvalidAttributeValuesError, NotFoundError
from lightly_studio.models.attribute import AttributeValueCreate
from lightly_studio.resolvers import attribute_resolver, collection_resolver


def validate_values(
    session: Session, collection_id: UUID, values: Sequence[AttributeValueCreate]
) -> None:
    """Check that attribute values can be stored on an annotation of a collection.

    The database does not check that an attribute is in the dataset of the annotation. It does check
    that an option belongs to its attribute. This function checks the option first, to give a clear
    error before the insert.

    Args:
        session: The database session.
        collection_id: The ID of a collection of the dataset that has the attributes.
        values: The values to check.

    Raises:
        NotFoundError: If the collection does not exist.
        InvalidAttributeValuesError: If two values are for the same attribute, if the dataset does
            not have the attribute of a value, or if the attribute does not have the option of a
            value.
    """
    if not values:
        return
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise NotFoundError(f"Collection {collection_id} does not exist.")
    unique_attribute_ids = {value.attribute_id for value in values}
    if len(unique_attribute_ids) < len(values):
        raise InvalidAttributeValuesError(
            "An annotation can have only one value for each attribute."
        )
    attributes = attribute_resolver.get_all_by_dataset_id(
        session=session, dataset_id=collection.dataset_id
    )
    option_ids_by_attribute_id = {
        attribute.attribute_id: {option.attribute_option_id for option in attribute.options}
        for attribute in attributes
    }
    for value in values:
        option_ids = option_ids_by_attribute_id.get(value.attribute_id)
        if option_ids is None:
            raise InvalidAttributeValuesError(
                f"Attribute {value.attribute_id} is not in the dataset."
            )
        if value.attribute_option_id not in option_ids:
            raise InvalidAttributeValuesError(
                f"Option {value.attribute_option_id} is not an option of attribute"
                f" {value.attribute_id}."
            )
