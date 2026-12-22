"""Create classification annotations in bulk."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.resolvers import annotation_resolver
from lightly_studio.resolvers.annotation_resolver.bulk_create_classifications import (
    BulkCreateClassificationsResult,
)
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def bulk_create_classifications(
    session: Session,
    parent_collection_id: UUID,
    parent_sample_ids_query: SelectOfScalar[UUID],
    class_name: str,
    annotation_collection_name: str | None = None,
) -> BulkCreateClassificationsResult:
    """Create a classification for each sample that a query returns.

    Skips the samples that already have the classification. The create runs as one write block, see
    `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        parent_collection_id: The ID of the collection of the samples.
        parent_sample_ids_query: The query that returns the IDs of the samples.
        class_name: The name of the annotation class. The function creates a missing class.
        annotation_collection_name: The name of the annotation source. None uses the default.

    Returns:
        The IDs of the new annotations, and the number of created and skipped annotations.

    Raises:
        ValueError: If the collection does not exist.
    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_CREATE
    ) as writes:
        result = annotation_resolver.bulk_create_classifications(
            session=session,
            parent_collection_id=parent_collection_id,
            parent_sample_ids_query=parent_sample_ids_query,
            class_name=class_name,
            annotation_collection_name=annotation_collection_name,
        )
        writes.did_create(
            entity_type=EntityType.ANNOTATION, entity_ids=result.created_annotation_ids
        )
    return result
