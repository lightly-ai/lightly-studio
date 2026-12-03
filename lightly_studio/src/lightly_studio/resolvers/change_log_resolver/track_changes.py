"""Record the changes that a block of code makes to annotations or captions."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.change_log import ChangeEntityType
from lightly_studio.resolvers import change_log_resolver
from lightly_studio.resolvers.change_log_resolver import (
    load_annotation_snapshots,
    load_caption_snapshots,
)
from lightly_studio.resolvers.change_log_resolver.record_changes import Snapshot


class ChangeTracker:
    """The entities that one tracked block changes.

    The block registers the entities that it creates, and the existing entities that it finds
    only while it runs. The tracker snapshots them before and after the block.
    """

    def __init__(self, session: Session, entity_type: ChangeEntityType) -> None:
        """Creates a tracker with no entities."""
        self.session = session
        self.entity_type = entity_type
        self.before: dict[UUID, Snapshot] = {}
        self.entity_ids: set[UUID] = set()

    def add_existing(self, entity_ids: Sequence[UUID]) -> None:
        """Snapshots entities before the block changes them. Call it before the change."""
        new_ids = [entity_id for entity_id in entity_ids if entity_id not in self.entity_ids]
        self.entity_ids.update(new_ids)
        self.before.update(
            _load_snapshots(session=self.session, entity_type=self.entity_type, entity_ids=new_ids)
        )

    def add_created(self, entity_ids: Sequence[UUID]) -> None:
        """Registers entities that the block created."""
        self.entity_ids.update(entity_ids)

    def load_after(self) -> Mapping[UUID, Snapshot]:
        """Snapshots all registered entities in their current state."""
        return _load_snapshots(
            session=self.session, entity_type=self.entity_type, entity_ids=list(self.entity_ids)
        )


_active_trackers: dict[ChangeEntityType, ContextVar[ChangeTracker | None]] = {
    entity_type: ContextVar(f"change_log_tracker_{entity_type.value}", default=None)
    for entity_type in ChangeEntityType
}


@contextmanager
def track_changes(
    session: Session,
    action_type: str,
    entity_type: ChangeEntityType,
    entity_ids: Sequence[UUID],
    commit: bool,
) -> Iterator[ChangeTracker]:
    """Records the changes of the block as one change log action.

    The block must flush its changes, not commit them. Then the changes and their record are
    saved in one commit. If the block commits, the record is saved in a later commit.

    A tracker that starts in the block of another tracker of the same session joins it. Only
    the outermost tracker saves the action.

    Args:
        session: Database session.
        action_type: The kind of action, for example `annotation.update_geometry`.
        entity_type: The kind of the entities.
        entity_ids: The existing entities that the block can change.
        commit: Whether to commit after the record is added. If False, the caller owns the
            transaction: the tracker only flushes, and does not roll back on an error.

    Yields:
        The tracker, to register the entities that the block creates or finds.
    """
    active_tracker = _active_trackers[entity_type].get()
    if active_tracker is not None and active_tracker.session is session:
        active_tracker.add_existing(entity_ids=entity_ids)
        yield active_tracker
        return

    tracker = ChangeTracker(session=session, entity_type=entity_type)
    tracker.add_existing(entity_ids=entity_ids)
    token = _active_trackers[entity_type].set(tracker)
    try:
        yield tracker
    except Exception:
        if commit:
            session.rollback()
        raise
    finally:
        _active_trackers[entity_type].reset(token)

    change_log_resolver.record_changes(
        session=session,
        action_type=action_type,
        entity_type=entity_type,
        before=tracker.before,
        after=tracker.load_after(),
    )
    if commit:
        session.commit()
    else:
        session.flush()


def _load_snapshots(
    session: Session, entity_type: ChangeEntityType, entity_ids: Sequence[UUID]
) -> Mapping[UUID, Snapshot]:
    if entity_type == ChangeEntityType.ANNOTATION:
        return load_annotation_snapshots.load_annotation_snapshots(
            session=session, annotation_ids=entity_ids
        )
    return load_caption_snapshots.load_caption_snapshots(session=session, caption_ids=entity_ids)
