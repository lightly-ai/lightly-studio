"""Delete an annotation by its ID."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import annotations_service


def delete_annotation(session: Session, annotation_id: UUID) -> None:
    """Delete an annotation by its ID.

    The delete also deletes the captions of the annotation. It runs as one write block, see
    `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        annotation_id: ID of the annotation to delete.

    Raises:
        NotFoundError: If the annotation does not exist.
    """
    if annotation_resolver.get_by_id(session=session, annotation_id=annotation_id) is None:
        raise NotFoundError(f"Annotation {annotation_id} not found.")
    annotations_service.delete_existing_annotations(session=session, annotation_ids=[annotation_id])
