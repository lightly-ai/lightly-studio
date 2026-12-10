"""Assign the sampled IDs to their result tag."""

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.database import db_insert
from lightly_studio.models.tag import TagTable
from lightly_studio.resolvers import tag_resolver


def create_result_tag(
    session: Session,
    collection_id: UUID,
    tag_name: str,
    selected_sample_ids: Sequence[UUID],
    existing_tag_id: UUID | None,
) -> None:
    """Assign to the validated preselection or create a new tag with an exclusive name."""
    tag_id = existing_tag_id
    if tag_id is None:
        tag = TagTable(name=tag_name, collection_id=collection_id)
        db_insert.insert_ignoring_conflicts(
            session=session, table=TagTable, rows=[tag.model_dump()]
        )
        tag_id = tag.tag_id
    assigned = tag_resolver.add_sample_ids_to_tag_id(
        session=session, tag_id=tag_id, sample_ids=list(selected_sample_ids)
    )
    if assigned is None:
        raise ValueError("The tag was removed or its name is already in use.")
