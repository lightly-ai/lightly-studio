"""Reports the changes of a write to the recorder of the current action."""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterator
from contextvars import ContextVar
from uuid import UUID

from sqlmodel import Session

from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_type import AnnotationAction
from lightly_studio.change_log.recorder import CreatedAnnotations

_is_block_active: ContextVar[bool] = ContextVar("record_annotation_changes_active", default=False)


@contextlib.contextmanager
def record_annotation_changes(
    session: Session,
    action_type: AnnotationAction,
    annotation_ids: Collection[UUID],
) -> Iterator[CreatedAnnotations]:
    """Reports the changes that the block makes to annotations as one action of a user.

    The block adds the IDs of the annotations that it creates to the yielded
    `CreatedAnnotations`. The recorder adds the change to the session after the block, so commit
    right after the block. If the block commits itself, the change is in the next commit. If the
    block raises, nothing is reported. One action of a user is one block, so blocks cannot be
    nested.

    Args:
        session: The session of the write.
        action_type: The kind of action.
        annotation_ids: The annotations that the block may update or delete, in no order. Empty
            if the block only creates annotations. The recorder reads them before the block.

    Raises:
        RuntimeError: If no entry point set the action context, or if another block is active.
    """
    recorder = action_context.current_action_context().recorder
    with (
        _single_block(),
        recorder.track_annotations(
            session=session, action_type=action_type, annotation_ids=annotation_ids
        ) as created,
    ):
        yield created


@contextlib.contextmanager
def _single_block() -> Iterator[None]:
    if _is_block_active.get():
        raise RuntimeError("Another block of record_annotation_changes is active.")
    token = _is_block_active.set(True)
    try:
        yield
    finally:
        _is_block_active.reset(token)
