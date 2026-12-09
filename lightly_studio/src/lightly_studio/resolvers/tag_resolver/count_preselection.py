"""Count differences between a tag and a filtered set of candidates."""

from uuid import UUID

from sqlmodel import Session, col, func, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.models.sample import SampleTagLinkTable


def count_preselection(
    session: Session, tag_id: UUID, candidates: SelectOfScalar[UUID]
) -> tuple[int, int]:
    """Return the number of untagged candidates and tagged samples outside the candidates."""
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
    return available, outside_filter
