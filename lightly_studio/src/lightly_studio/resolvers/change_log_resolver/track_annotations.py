"""Record the changes that a block of code makes to annotations."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.change_log import ChangeEntityType
from lightly_studio.resolvers.change_log_resolver import track_changes
from lightly_studio.resolvers.change_log_resolver.track_changes import ChangeTracker


@contextmanager
def track_annotations(
    session: Session,
    action_type: str,
    annotation_ids: Sequence[UUID] = (),
    commit: bool = True,
) -> Iterator[ChangeTracker]:
    """Records the annotation changes of the block as one change log action.

    See `track_changes` for the transaction and nesting rules.

    Args:
        session: Database session.
        action_type: The kind of action, for example `annotation.update_geometry`.
        annotation_ids: The existing annotations that the block can change.
        commit: Whether to commit after the record is added.

    Yields:
        The tracker, to register the annotations that the block creates or finds.
    """
    with track_changes.track_changes(
        session=session,
        action_type=action_type,
        entity_type=ChangeEntityType.ANNOTATION,
        entity_ids=annotation_ids,
        commit=commit,
    ) as tracker:
        yield tracker
