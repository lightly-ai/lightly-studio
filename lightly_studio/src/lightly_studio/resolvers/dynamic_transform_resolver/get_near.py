"""Read dynamic transform edges near a capture time."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.dynamic_transform import DynamicTransformEdge, DynamicTransformTable


def get_near(
    session: Session,
    recording_id: UUID,
    start_ns: int,
    end_ns: int,
) -> list[DynamicTransformEdge]:
    """Return the edges of a recording whose capture time is in ``[start_ns, end_ns]``."""
    edge_columns = [
        col(getattr(DynamicTransformTable, field_name))
        for field_name in DynamicTransformEdge._fields
    ]
    # A sequence can have tens of thousands of edges. The connection skips the ORM
    # result processing, which takes longer than the query for this many rows. The
    # connection does not flush the session, so flush it to read the pending edges.
    session.flush()
    rows = (
        session.connection()
        .execute(
            select(*edge_columns).where(
                col(DynamicTransformTable.recording_id) == recording_id,
                col(DynamicTransformTable.timestamp_ns) >= start_ns,
                col(DynamicTransformTable.timestamp_ns) <= end_ns,
            )
        )
        .all()
    )
    return [DynamicTransformEdge._make(row) for row in rows]


def has_any(session: Session, recording_id: UUID) -> bool:
    """Return whether the recording has any stored dynamic transform."""
    row_id = session.exec(
        select(DynamicTransformTable.dynamic_transform_id)
        .where(col(DynamicTransformTable.recording_id) == recording_id)
        .limit(1)
    ).first()
    return row_id is not None
