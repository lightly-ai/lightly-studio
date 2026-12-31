"""Add options to an attribute."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func
from sqlmodel import Session, col, select

from lightly_studio.models.attribute import AttributeOptionTable


def add_options(session: Session, attribute_id: UUID, option_names: Sequence[str]) -> None:
    """Add options after the last option of an attribute.

    The caller checks the names and commits the session, so that it can make more changes in the
    same transaction. See `attribute_service.add_attributes`.

    Args:
        session: The database session.
        attribute_id: The ID of the attribute.
        option_names: The names of the new options, in display order.
    """
    last_position = session.exec(
        select(func.max(AttributeOptionTable.position)).where(
            col(AttributeOptionTable.attribute_id) == attribute_id
        )
    ).one()
    first_position = 0 if last_position is None else last_position + 1
    session.add_all(
        AttributeOptionTable(attribute_id=attribute_id, name=name, position=position)
        for position, name in enumerate(option_names, start=first_position)
    )
    session.flush()
