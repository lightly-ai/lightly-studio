"""Count available samples before extending a sampling tag."""

from uuid import UUID

from pydantic import BaseModel
from sqlmodel import Session, col, func, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.models.sample import SampleTagLinkTable
from lightly_studio.resolvers import tag_resolver


class PreselectionCounts(BaseModel):
    """Available candidates and retained samples outside the filter."""

    available: int
    outside_filter: int


def count(
    session: Session, collection_id: UUID, tag_id: UUID, candidates: SelectOfScalar[UUID]
) -> PreselectionCounts:
    """Count the samples unique to each set in a single database query."""
    tag = tag_resolver.get_by_id(session=session, tag_id=tag_id)
    if tag is None or tag.collection_id != collection_id:
        raise ValueError("Invalid preselected sample tag.")

    filtered = candidates.subquery()
    retained = (
        select(SampleTagLinkTable.sample_id).where(col(SampleTagLinkTable.tag_id) == tag_id)
    ).subquery()
    # In a full join, a missing counterpart identifies a member of only one set.
    query = select(
        func.count().filter(retained.c.sample_id.is_(None)),
        func.count().filter(filtered.c.sample_id.is_(None)),
    ).select_from(filtered.join(retained, filtered.c.sample_id == retained.c.sample_id, full=True))
    available, outside_filter = session.exec(query).one()
    return PreselectionCounts(available=available, outside_filter=outside_filter)
