"""Lock the annotations of an object track."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable


def lock_by_object_track_id(session: Session, object_track_id: UUID) -> None:
    """Lock the annotations of an object track until the transaction ends.

    Another transaction that changes one of them waits. Read the annotations after this call,
    because another transaction can change them while this one waits.

    Lock annotations before the dataset row. Two transactions that lock them in a different
    order can deadlock.

    DuckDB has no row locks, so the function does nothing there.

    Args:
        session: Database session.
        object_track_id: The ID of the object track.
    """
    if session.get_bind().dialect.name == "postgresql":
        session.exec(
            select(AnnotationBaseTable.sample_id)
            .where(col(AnnotationBaseTable.object_track_id) == object_track_id)
            .order_by(col(AnnotationBaseTable.sample_id))
            .with_for_update(key_share=True)
        ).all()
