"""Resolver for operations for setting metadata."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.metadata import SampleMetadataTable
from lightly_studio.utils import batching


def bulk_update_metadata(
    session: Session,
    sample_metadata: list[tuple[UUID, Mapping[str, Any]]],
) -> None:
    """Bulk insert or update metadata for multiple samples.

    If a sample does not have metadata, a new metadata row is created.
    If a sample already has metadata, the new key-value pairs are merged with the existing metadata.

    Args:
        session: The database session.
        sample_metadata: list of (sample_id, metadata_mapping) tuples.
    """
    # TODO(Mihnea, 10/2025): Consider using SQLAlchemy's bulk operations
    #  (Session.bulk_insert/update_mappings) if performance becomes a bottleneck.
    if not sample_metadata:
        return

    # Get all existing metadata rows for the given sample IDs.
    sample_ids = [s[0] for s in sample_metadata]
    sample_id_to_existing_metadata: dict[UUID, SampleMetadataTable] = {}
    for batch in batching.batched(items=sample_ids):
        existing_metadata = session.exec(
            select(SampleMetadataTable).where(col(SampleMetadataTable.sample_id).in_(batch))
        ).all()
        sample_id_to_existing_metadata.update({meta.sample_id: meta for meta in existing_metadata})

    for sample_id, new_metadata in sample_metadata:
        metadata = sample_id_to_existing_metadata.get(sample_id)
        if metadata is None:
            metadata = SampleMetadataTable(sample_id=sample_id)
            sample_id_to_existing_metadata[sample_id] = metadata
        for key, value in new_metadata.items():
            metadata.set_value(key, value)
        session.add(metadata)

    session.commit()
