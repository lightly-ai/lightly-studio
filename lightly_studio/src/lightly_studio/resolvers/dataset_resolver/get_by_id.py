"""Find a dataset by its ID."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.dataset import DatasetTable


def get_by_id(session: Session, dataset_id: UUID) -> DatasetTable | None:
    """Find a dataset by its ID.

    Args:
        session: The database session.
        dataset_id: The ID of the dataset.

    Returns:
        The dataset, or None if it does not exist.
    """
    return session.get(DatasetTable, dataset_id)
