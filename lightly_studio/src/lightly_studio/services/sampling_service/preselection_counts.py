"""Count available samples before extending a sampling tag."""

from uuid import UUID

from pydantic import BaseModel
from sqlmodel import Session
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.resolvers import tag_resolver


class PreselectionCounts(BaseModel):
    """Counts of additional candidates, out-of-filter tagged samples, and all tagged samples."""

    available: int
    outside_filter: int
    retained: int


def count(
    session: Session, collection_id: UUID, tag_id: UUID, candidates: SelectOfScalar[UUID]
) -> PreselectionCounts:
    """Validate the tag and count the differences from the candidate pool."""
    tag = tag_resolver.get_by_id(session=session, tag_id=tag_id)
    if tag is None or tag.collection_id != collection_id:
        raise ValueError("Invalid preselected sample tag.")

    available, outside_filter, retained = tag_resolver.count_preselection(
        session=session, tag_id=tag_id, candidates=candidates
    )
    return PreselectionCounts(available=available, outside_filter=outside_filter, retained=retained)
