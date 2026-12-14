"""Report the changes that a block of code makes to annotations to the change log."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import event
from sqlmodel import Session

from lightly_studio.change_log import recorder
from lightly_studio.change_log.recorder import (
    Change,
    ChangeEntityType,
    ChangeOp,
    ChangeRecorder,
    EntityChange,
)
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot
from lightly_studio.resolvers import change_log_resolver

_is_block_active: ContextVar[bool] = ContextVar("change_log_is_block_active", default=False)


@dataclass
class CreatedAnnotations:
    """The annotations that a block of `record_annotation_changes` creates.

    Attributes:
        annotation_ids: The IDs of the created annotations.
    """

    annotation_ids: set[UUID] = field(default_factory=set)

    def add(self, annotation_ids: Sequence[UUID]) -> None:
        """Adds annotations that the block created."""
        self.annotation_ids.update(annotation_ids)


@contextmanager
def record_annotation_changes(
    session: Session,
    action_type: str,
    annotation_ids: Sequence[UUID] = (),
) -> Iterator[CreatedAnnotations]:
    """Reports the annotation changes of the block to the change log as one change.

    The function loads the snapshots of the annotations before and after the block. It reports
    one entity change for each annotation whose snapshot is different. If the recorder does not
    record, the function loads no snapshots.

    The block makes all the changes, and must not commit. The recorder adds the change to the
    transaction of the block, and the caller commits both after the block. If the block raises,
    the function reports nothing. Blocks cannot be nested.

    Args:
        session: Database session.
        action_type: The kind of action, for example `annotation.update_geometry`.
        annotation_ids: The existing annotations that the block can change or delete. They
            must be in one annotation collection.

    Yields:
        The annotations that the block creates. The block adds the ID of each one, else the
        change log does not get the create.

    Raises:
        RuntimeError: If no entry point set the action context, if another block is active, or
            if the block commits.
        ValueError: If the changed annotations are in more than one collection.
    """
    change_recorder = recorder.get_recorder()
    with _single_block(), _no_commit(session=session):
        if not change_recorder.is_recording:
            yield CreatedAnnotations()
            return
        with _record_changes(
            session=session,
            change_recorder=change_recorder,
            action_type=action_type,
            annotation_ids=annotation_ids,
        ) as created:
            yield created


@contextmanager
def _single_block() -> Iterator[None]:
    if _is_block_active.get():
        raise RuntimeError("Another block of record_annotation_changes is active.")
    token = _is_block_active.set(True)
    try:
        yield
    finally:
        _is_block_active.reset(token)


@contextmanager
def _no_commit(session: Session) -> Iterator[None]:
    commit_count = 0

    def count_commit(_session: Session) -> None:
        nonlocal commit_count
        commit_count += 1

    event.listen(session, "after_commit", count_commit)
    try:
        yield
    finally:
        event.remove(session, "after_commit", count_commit)
    if commit_count > 0:
        raise RuntimeError(
            "The block of record_annotation_changes committed. The change log cannot keep "
            "the edit and its change in one commit."
        )


@contextmanager
def _record_changes(
    session: Session,
    change_recorder: ChangeRecorder,
    action_type: str,
    annotation_ids: Sequence[UUID],
) -> Iterator[CreatedAnnotations]:
    session.flush()
    before = change_log_resolver.get_annotation_snapshots(
        session=session, annotation_ids=annotation_ids
    )
    created = CreatedAnnotations()
    yield created
    session.flush()
    after = change_log_resolver.get_annotation_snapshots(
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
    latest_snapshots = {**before, **after}
    changed_snapshots = [
        snapshot
        for annotation_id, snapshot in latest_snapshots.items()
        if before.get(annotation_id) != after.get(annotation_id)
    ]
    if not changed_snapshots:
        return None
    collection_ids = {snapshot.collection_id for snapshot in changed_snapshots}
    if len(collection_ids) > 1:
        raise ValueError(
            f"The annotations of one change must be in one collection, got {len(collection_ids)}."
        )
    return Change(
        action_type=action_type,
        collection_id=collection_ids.pop(),
        entities=[
            _get_entity_change(
                latest=latest,
                before=before.get(latest.sample_id),
                after=after.get(latest.sample_id),
            )
            for latest in changed_snapshots
        ],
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
