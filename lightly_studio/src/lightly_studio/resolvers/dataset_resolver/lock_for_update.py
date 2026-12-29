"""Lock a dataset row until the end of the transaction."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.dataset import DatasetTable


def lock_for_update(session: Session, dataset_id: UUID) -> None:
    """Lock the dataset row, so that other transactions that lock it wait for this one.

    DuckDB has no row locks, so the function does nothing there. One process owns a DuckDB
    database, so the caller must use a process lock for it.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset.
    """
    if session.get_bind().dialect.name == "postgresql":
        session.exec(
            select(DatasetTable.dataset_id)
            .where(col(DatasetTable.dataset_id) == dataset_id)
            .with_for_update()
        ).one_or_none()
