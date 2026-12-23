"""Delete an annotation class with all its annotations."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import annotation_label_resolver, annotation_resolver
from lightly_studio.services import annotations_service
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType


def delete_annotation_label(session: Session, label_id: UUID) -> None:
    """Delete an annotation class, its annotations and their captions.

    The delete runs as one write block, see `recorder.record_writes`. It is not atomic, see
    ``annotation_resolver.delete_annotations_by_ids``.

    Args:
        session: Database session for executing the operation.
        label_id: The ID of the annotation class.

    Raises:
        NotFoundError: If the annotation class does not exist.
    """
    if annotation_label_resolver.get_by_id(session=session, label_id=label_id) is None:
        raise NotFoundError(f"Annotation class {label_id} not found.")
    with recorder.record_writes(session=session, action_type=ActionType.ANNOTATION_DELETE_CLASS):
        annotations_service.delete_existing_annotations(
            session=session,
            annotation_ids=annotation_resolver.get_ids_by_label_ids(
                session=session, annotation_label_ids=[label_id]
            ),
        )
        # The resolver deletes the label only, so each deleted annotation above has a name.
        annotation_label_resolver.delete(session=session, label_id=label_id)
