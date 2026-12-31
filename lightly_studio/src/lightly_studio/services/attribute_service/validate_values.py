"""Validate attribute values before they are stored."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import InvalidAttributeValuesError
from lightly_studio.models.attribute import AttributeValueCreate
from lightly_studio.resolvers import attribute_resolver


def validate_values(
    session: Session, dataset_id: UUID, values: Sequence[AttributeValueCreate]
) -> None:
    """Check that attribute values can be stored on an annotation of a dataset.

    The database does not check that an attribute is in the dataset of the annotation. It does check
    that an option belongs to its attribute. This function checks the option first, to give a clear
    error before the insert.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset of the annotation.
        values: The values to check.

    Raises:
        InvalidAttributeValuesError: If two values are for the same attribute, if the dataset does
            not have the attribute of a value, or if the attribute does not have the option of a
            value.
    """
    validate_values_of_annotations(
        session=session, dataset_id=dataset_id, values_by_annotation=[values]
    )


def validate_values_of_annotations(
    session: Session,
    dataset_id: UUID,
    values_by_annotation: Sequence[Sequence[AttributeValueCreate]],
) -> None:
    """Check the attribute values of many annotations, like `validate_values` for each one.

    Reads the attributes of the dataset at most once, and not at all without a value.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset of the annotations.
        values_by_annotation: The values to check, one sequence for each annotation.

    Raises:
        InvalidAttributeValuesError: If the values of an annotation are not valid.
    """
    if not any(values_by_annotation):
        return
    attributes = attribute_resolver.get_all_by_dataset_id(session=session, dataset_id=dataset_id)
    option_ids_by_attribute_id = {
        attribute.attribute_id: {option.attribute_option_id for option in attribute.options}
        for attribute in attributes
    }
    for values in values_by_annotation:
        _check_values(values=values, option_ids_by_attribute_id=option_ids_by_attribute_id)


def _check_values(
    values: Sequence[AttributeValueCreate],
    option_ids_by_attribute_id: Mapping[UUID, set[UUID]],
) -> None:
    unique_attribute_ids = {value.attribute_id for value in values}
    if len(unique_attribute_ids) < len(values):
        raise InvalidAttributeValuesError(
            "An annotation can have only one value for each attribute."
        )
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
