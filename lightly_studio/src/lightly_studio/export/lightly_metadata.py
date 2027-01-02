"""Builds the LightlyStudio metadata record of an annotation MCAP file."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import ExportError
from lightly_studio.resolvers import collection_resolver

LIGHTLY_METADATA_RECORD_NAME = "lightly_metadata"


def lightly_metadata_record(
    session: Session, annotation_collection_id: UUID
) -> tuple[str, dict[str, str]]:
    """Returns the metadata record that names the dataset and the annotation source.

    Args:
        session: The database session.
        annotation_collection_id: The annotation source the cuboids are exported from.

    Returns:
        A `(name, data)` pair. The name is `lightly_metadata`. The data has the keys
        `dataset_name`, `dataset_id`, `annotation_source_name` and `annotation_source_id`.

    Raises:
        ExportError: If the annotation source does not exist.
    """
    annotation_collection = collection_resolver.get_by_id(
        session=session, collection_id=annotation_collection_id
    )
    if annotation_collection is None:
        raise ExportError(f"Annotation source {annotation_collection_id} not found.")
    dataset_collection = collection_resolver.get_root_collection(
        session=session, collection_id=annotation_collection_id
    )
    return (
        LIGHTLY_METADATA_RECORD_NAME,
        {
            "dataset_name": dataset_collection.name,
            "dataset_id": str(dataset_collection.dataset_id),
            "annotation_source_name": annotation_collection.name,
            "annotation_source_id": str(annotation_collection.collection_id),
        },
    )
