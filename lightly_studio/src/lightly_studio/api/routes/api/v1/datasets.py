"""Helpers of the v1 routes for datasets."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.models.dataset import DatasetTable


def validate_dataset_exists(session: Session, dataset_id: UUID) -> None:
    """Make sure that the dataset exists.

    Raises:
        NotFoundError: If the dataset does not exist.
    """
    if session.get(DatasetTable, dataset_id) is None:
        raise NotFoundError(f"Dataset with ID {dataset_id} not found.")
