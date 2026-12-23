"""Update the label of an annotation."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
)
from lightly_studio.models.annotation_label import AnnotationLabelCreate
from lightly_studio.resolvers import (
    annotation_label_resolver,
    annotation_resolver,
    evaluation_run_resolver,
)
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def update_annotation_label(
    session: Session, annotation_id: UUID, label_name: str
) -> AnnotationBaseTable:
    """Update the label of an annotation.

    The update runs as one write block, see `recorder.record_writes`.

    Args:
        session: Database session for executing the operation.
        annotation_id: UUID of the annotation to update.
        label_name: New label to assign to the annotation.

    Returns:
        The updated annotation with the new label assigned.

    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_UPDATE_CLASS
    ) as writes:
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id])
        annotation = annotation_resolver.get_by_id(session=session, annotation_id=annotation_id)
        if annotation is None:
            raise ValueError(f"Annotation with id {annotation_id} does not exist.")

        # Capture collection_id before the update; the resolver returns a detached copy.
        collection_id = annotation.annotation_collection_id

        # Get dataset ID from the annotation's current label
        dataset_id = annotation.annotation_label.dataset_id
        annotation_label = annotation_label_resolver.get_by_label_name(
            session=session,
            dataset_id=dataset_id,
            label_name=label_name,
        )

        if not annotation_label:
            annotation_label = annotation_label_resolver.create(
                session=session,
                label=AnnotationLabelCreate(
                    dataset_id=dataset_id,
                    annotation_label_name=label_name,
                ),
            )

        result = annotation_resolver.update_annotation_label(
            session,
            annotation_id,
            annotation_label.annotation_label_id,
        )
        evaluation_run_resolver.mark_stale_by_collection_id(
            session=session,
            collection_id=collection_id,
        )
        return result
