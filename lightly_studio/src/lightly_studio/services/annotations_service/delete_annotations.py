"""Delete annotations by their IDs."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import annotations_service


def delete_annotations(session: Session, annotation_ids: Sequence[UUID]) -> None:
    """Delete annotations by ID. Delete nothing if an annotation does not exist.

    The delete also deletes the captions of the annotations. It is one write block,
    and the function commits it.

    Args:
        session: Database session for executing the operation.
        annotation_ids: The IDs of the annotations to delete.

    Raises:
        NotFoundError: If an annotation does not exist.
    """
    found = annotation_resolver.get_by_ids(session=session, annotation_ids=annotation_ids)
    missing_ids = set(annotation_ids) - {annotation.sample_id for annotation in found}
    if missing_ids:
        raise NotFoundError(f"Annotations not found: {sorted(str(id_) for id_ in missing_ids)}")
    annotations_service.delete_existing_annotations(session=session, annotation_ids=annotation_ids)
