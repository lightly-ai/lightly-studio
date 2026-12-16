"""Implementation of create function for tags."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from lightly_studio.models.tag import TagCreate, TagTable
from lightly_studio.resolvers import tag_resolver


def create(session: Session, tag: TagCreate, sample_ids: Sequence[UUID] | None = None) -> TagTable:
    """Create a new tag in the database."""
    db_tag = TagTable.model_validate(tag)
    session.add(db_tag)
    try:
        if sample_ids:
            # Assignment commits the tag and its initial membership together.
            session.flush()
            tag_resolver.add_sample_ids_to_tag_id(
                session=session, tag_id=db_tag.tag_id, sample_ids=sample_ids
            )
        else:
            session.commit()
            session.refresh(db_tag)
    except (ValueError, SQLAlchemyError):
        session.rollback()
        raise
    return db_tag
