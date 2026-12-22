"""Implementation of create_from_query function for tags."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.models.tag import TagCreate, TagTable
from lightly_studio.resolvers import tag_resolver


def create_from_query(
    session: Session, tag: TagCreate, sample_ids_query: SelectOfScalar[UUID]
) -> TagTable:
    """Create a tag with the samples that the query returns, in one transaction.

    Raises:
        ValueError: If the query returns no samples.
    """
    if session.exec(sample_ids_query.limit(1)).first() is None:
        raise ValueError("No samples match, so the tag would be empty.")
    db_tag = TagTable.model_validate(tag)
    session.add(db_tag)
    try:
        session.flush()
        # Assignment commits the tag and its initial membership together.
        tag_resolver.add_samples_to_tag_from_query(
            session=session, tag_id=db_tag.tag_id, sample_ids_query=sample_ids_query
        )
    except SQLAlchemyError:
        session.rollback()
        raise
    return db_tag
