"""Report the changes that a block of code makes to annotations to the change log."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from uuid import UUID

from sqlmodel import Session

from lightly_studio.change_log import recorder
from lightly_studio.change_log.recorder import Change, ChangeEntityType, ChangeOp, EntityChange
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot
from lightly_studio.resolvers import change_log_resolver


class CreatedAnnotations:
    """The annotations that a tracked block creates.

    Attributes:
        annotation_ids: The IDs of the created annotations.
    """

    def __init__(self) -> None:
        """Creates an empty set of annotations."""
        self.annotation_ids: set[UUID] = set()

    def add(self, annotation_ids: Sequence[UUID]) -> None:
        """Adds annotations that the block created."""
        self.annotation_ids.update(annotation_ids)


@contextmanager
def track_annotations(
    session: Session,
    action_type: str,
    annotation_ids: Sequence[UUID] = (),
) -> Iterator[CreatedAnnotations]:
    """Reports the annotation changes of the block to the change log as one change.

    The function snapshots the annotations before and after the block. It reports one entity
    change for each annotation whose snapshot is different. If the recorder does not record,
    the function loads no snapshots.

    The block must not commit. The recorder adds the change to the transaction of the block,
    and the caller commits both after the block. If the block raises, the function reports
    nothing.

    Args:
        session: Database session.
        action_type: The kind of action, for example `annotation.update_geometry`.
        annotation_ids: The existing annotations that the block can change or delete.

    Yields:
        The annotations that the block creates. The block adds the ID of each one.

    Raises:
        RuntimeError: If no entry point set the action context.
    """
    change_recorder = recorder.get_recorder()
    created = CreatedAnnotations()
    if not change_recorder.is_recording:
        yield created
        return

    before = change_log_resolver.load_annotation_snapshots(
        session=session, annotation_ids=annotation_ids
    )
    yield created
    session.flush()
    after = change_log_resolver.load_annotation_snapshots(
        session=session, annotation_ids=[*annotation_ids, *created.annotation_ids]
    )
    change = _get_change(action_type=action_type, before=before, after=after)
    if change is not None:
        change_recorder.record(session=session, change=change)


def _get_change(
    action_type: str,
    before: Mapping[UUID, AnnotationSnapshot],
    after: Mapping[UUID, AnnotationSnapshot],
) -> Change | None:
    """Returns the change of the annotations, or None if no annotation changed."""
    latest_snapshots = {**before, **after}
    entities = [
        _get_entity_change(
            latest=latest,
            before=before.get(annotation_id),
            after=after.get(annotation_id),
        )
        for annotation_id, latest in latest_snapshots.items()
        if before.get(annotation_id) != after.get(annotation_id)
    ]
    if not entities:
        return None
    # All annotations of one action on the sample page are in one annotation collection.
    any_snapshot = next(iter(latest_snapshots.values()))
    return Change(
        action_type=action_type,
        collection_id=any_snapshot.collection_id,
        entities=entities,
    )


def _get_entity_change(
    latest: AnnotationSnapshot,
    before: AnnotationSnapshot | None,
    after: AnnotationSnapshot | None,
) -> EntityChange:
    return EntityChange(
        entity_type=ChangeEntityType.ANNOTATION,
        entity_id=latest.sample_id,
        owner_sample_id=latest.parent_sample_id,
        op=_get_op(before=before, after=after),
        before=before.to_json() if before else None,
        after=after.to_json() if after else None,
    )


def _get_op(before: AnnotationSnapshot | None, after: AnnotationSnapshot | None) -> ChangeOp:
    if before is None:
        return ChangeOp.CREATE
    if after is None:
        return ChangeOp.DELETE
    return ChangeOp.UPDATE
