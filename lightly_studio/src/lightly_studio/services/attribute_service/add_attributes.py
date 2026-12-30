"""Add attributes and options to a dataset by name."""

from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import InvalidAttributeDefinitionError
from lightly_studio.models.attribute import (
    AddedAttributes,
    AttributeDefinition,
    AttributeWithOptions,
)
from lightly_studio.resolvers import attribute_resolver, dataset_resolver

MAX_ATTRIBUTE_OPTIONS = 1000

# Two calls at the same time must not add the same name. This lock covers the threads of one
# process, and the lock on the dataset row covers the processes that share a PostgreSQL database.
_ADD_LOCK = threading.Lock()


def add_attributes(
    session: Session, dataset_id: UUID, definitions: Sequence[AttributeDefinition]
) -> AddedAttributes:
    """Add the attributes that a dataset does not have, and the options that its attributes miss.

    Names match ignoring case, and spaces around them are removed. New options go after the
    existing options. Nothing is deleted. Calls at the same time wait for each other.

    The function adds everything in one transaction, so an error adds nothing. It commits the
    session before that transaction, so changes that the caller did not commit are saved, also if
    an error follows.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset.
        definitions: The attributes that the dataset must have.

    Returns:
        The created attributes, and the number of existing attributes that got new options.

    Raises:
        InvalidAttributeDefinitionError: If a name or an option name is empty, if an attribute or
            one of its options is listed more than once, if an attribute has no options, or if an
            attribute gets more than `MAX_ATTRIBUTE_OPTIONS` options.
    """
    definitions = [_strip_names(definition=definition) for definition in definitions]
    _check_definitions(definitions=definitions)
    # A transaction that is already open can miss the attributes of an earlier call. It can also
    # lock the dataset row, so a commit after the wait for `_ADD_LOCK` can cause a deadlock.
    session.commit()
    with _ADD_LOCK:
        try:
            added = _write_missing(session=session, dataset_id=dataset_id, definitions=definitions)
            session.commit()
        except BaseException:
            # The session of the caller can stay open, so a later commit would write a part.
            session.rollback()
            raise
    return added


def _write_missing(
    session: Session, dataset_id: UUID, definitions: Sequence[AttributeDefinition]
) -> AddedAttributes:
    """Write what the dataset misses without a commit."""
    dataset_resolver.lock_for_update(session=session, dataset_id=dataset_id)
    existing_by_name = {
        attribute.name.lower(): attribute
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=session, dataset_id=dataset_id
        )
    }
    new_definitions = [
        definition for definition in definitions if definition.name.lower() not in existing_by_name
    ]
    missing_options = _get_missing_options(
        definitions=definitions, existing_by_name=existing_by_name
    )
    attribute_resolver.create_many(
        session=session, dataset_id=dataset_id, definitions=new_definitions
    )
    for attribute_id, option_names in missing_options.items():
        attribute_resolver.add_options(
            session=session, attribute_id=attribute_id, option_names=option_names
        )
    return AddedAttributes(created=new_definitions, updated_count=len(missing_options))


def _strip_names(definition: AttributeDefinition) -> AttributeDefinition:
    return AttributeDefinition(
        name=definition.name.strip(),
        option_names=[name.strip() for name in definition.option_names],
    )


def _check_definitions(definitions: Sequence[AttributeDefinition]) -> None:
    seen_names: set[str] = set()
    for definition in definitions:
        if not definition.name:
            raise InvalidAttributeDefinitionError("An attribute name must not be empty.")
        if definition.name.lower() in seen_names:
            raise InvalidAttributeDefinitionError(
                f"The attribute '{definition.name}' is in the list more than once, ignoring case."
            )
        seen_names.add(definition.name.lower())
        _check_options(definition=definition)


def _check_options(definition: AttributeDefinition) -> None:
    if not definition.option_names:
        raise InvalidAttributeDefinitionError(
            f"The attribute '{definition.name}' must have at least one option."
        )
    seen_names: set[str] = set()
    for name in definition.option_names:
        if not name:
            raise InvalidAttributeDefinitionError(
                f"The attribute '{definition.name}' has an empty option name."
            )
        if name.lower() in seen_names:
            raise InvalidAttributeDefinitionError(
                f"The attribute '{definition.name}' has the option '{name}' more than once, "
                "ignoring case."
            )
        seen_names.add(name.lower())
    _check_option_count(name=definition.name, count=len(definition.option_names))


def _check_option_count(name: str, count: int) -> None:
    if count > MAX_ATTRIBUTE_OPTIONS:
        raise InvalidAttributeDefinitionError(
            f"The attribute '{name}' can have at most {MAX_ATTRIBUTE_OPTIONS} options, "
            f"but it would have {count}."
        )


def _get_missing_options(
    definitions: Sequence[AttributeDefinition],
    existing_by_name: Mapping[str, AttributeWithOptions],
) -> dict[UUID, list[str]]:
    """Get the names of the options that each existing attribute misses, by attribute ID."""
    missing_options = {}
    for definition in definitions:
        existing = existing_by_name.get(definition.name.lower())
        if existing is None:
            continue
        existing_names = {option.name.lower() for option in existing.options}
        missing_names = [
            name for name in definition.option_names if name.lower() not in existing_names
        ]
        if not missing_names:
            continue
        _check_option_count(name=existing.name, count=len(existing.options) + len(missing_names))
        missing_options[existing.attribute_id] = missing_names
    return missing_options
