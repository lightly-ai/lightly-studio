"""Delete an annotation source with all its annotations."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import AnnotationSourceInUseError, NotFoundError
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.resolvers import (
    collection_resolver,
    evaluation_run_resolver,
    export_job_resolver,
    sample_resolver,
)
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType

# The delete removes the samples of these types. It leaves the rows of the other sample type
# tables, for example image or video, see ``collection_resolver.delete_subtree``.
_DELETABLE_SAMPLE_TYPES = {SampleType.ANNOTATION, SampleType.CAPTION}


def delete_annotation_source(
    session: Session, dataset_collection_id: UUID, annotation_source_id: UUID
) -> int:
    """Delete an annotation source, its annotations and the rows that point at it.

    The delete runs as one write block, see `recorder.record_writes`. It is not atomic, see
    ``annotation_resolver.delete_annotations_by_ids``.

    Args:
        session: Database session.
        dataset_collection_id: ID of the collection that owns the annotation source.
        annotation_source_id: ID of the annotation source collection.

    Returns:
        The number of deleted annotations.

    Raises:
        NotFoundError: If the collection has no annotation source with this ID.
        AnnotationSourceInUseError: If the annotation source or a descendant collection has
            other data attached, or evaluation runs or export jobs use one of them.
    """
    source = _get_annotation_source(
        session=session,
        dataset_collection_id=dataset_collection_id,
        annotation_source_id=annotation_source_id,
    )
    subtree = collection_resolver.get_subtree(session=session, collection_id=source.collection_id)
    _check_not_in_use(session=session, source=source, subtree=subtree)
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_DELETE_SOURCE
    ) as writes:
        writes.will_delete(
            entity_type=EntityType.ANNOTATION,
            entity_ids=lambda: _get_sample_ids(
                session=session, collections=subtree, sample_type=SampleType.ANNOTATION
            ),
        )
        writes.will_delete(
            entity_type=EntityType.CAPTION,
            entity_ids=lambda: _get_sample_ids(
                session=session, collections=subtree, sample_type=SampleType.CAPTION
            ),
        )
        return collection_resolver.delete_subtree(
            session=session, collection_id=source.collection_id
        )


def _get_sample_ids(
    session: Session, collections: Sequence[CollectionTable], sample_type: SampleType
) -> list[UUID]:
    """Return the IDs of the samples in the collections of the given sample type.

    A sample can stay after its caption is deleted. Its ID names no object, which `will_delete`
    allows.
    """
    return sample_resolver.get_ids_by_collection_ids(
        session=session,
        collection_ids=[
            collection.collection_id
            for collection in collections
            if collection.sample_type == sample_type
        ],
    )


def _get_annotation_source(
    session: Session, dataset_collection_id: UUID, annotation_source_id: UUID
) -> CollectionTable:
    """Return the annotation source collection that is a child of the given collection.

    Raises:
        NotFoundError: If the collection has no annotation source with this ID.
    """
    source = collection_resolver.get_by_id(session=session, collection_id=annotation_source_id)
    if (
        source is None
        or source.sample_type != SampleType.ANNOTATION
        or source.parent_collection_id != dataset_collection_id
    ):
        raise NotFoundError(f"Annotation source {annotation_source_id} not found.")
    return source


def _check_not_in_use(
    session: Session, source: CollectionTable, subtree: Sequence[CollectionTable]
) -> None:
    """Check that the annotation source and its descendant collections can be deleted.

    Raises:
        AnnotationSourceInUseError: If a collection of the subtree has samples of another type,
            or an evaluation run or an export job uses one of them.
    """
    other_data_names = sorted(
        collection.name
        for collection in subtree
        if collection.sample_type not in _DELETABLE_SAMPLE_TYPES
    )
    if other_data_names:
        raise AnnotationSourceInUseError(
            f"The annotation source '{source.name}' cannot be deleted because "
            f"it has data attached: {', '.join(other_data_names)}."
        )
    evaluation_run_names = sorted(
        name
        for collection in subtree
        for name in evaluation_run_resolver.get_names_by_collection_id(
            session=session, collection_id=collection.collection_id
        )
    )
    if evaluation_run_names:
        raise AnnotationSourceInUseError(
            f"The annotation source '{source.name}' is used by the evaluation runs "
            f"{', '.join(evaluation_run_names)}. Delete these evaluation runs first."
        )
    # TODO(Gabriel, 11/2026): Delete the export jobs and their files with the annotation source,
    # then remove this check.
    if export_job_resolver.exists_for_collection_ids(
        session=session,
        collection_ids=[collection.collection_id for collection in subtree],
    ):
        raise AnnotationSourceInUseError(
            f"The annotation source '{source.name}' cannot be deleted because it was exported."
        )
