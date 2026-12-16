"""Reports the changes of a write to the recorder of the current action."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass

from sqlmodel import Session

from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_type import ActionType
from lightly_studio.change_log.recorder import RecordedAction


@dataclass(frozen=True)
class _ActiveAction:
    session: Session
    action: RecordedAction


_active_action: ContextVar[_ActiveAction | None] = ContextVar(
    "change_log_active_action", default=None
)


@contextlib.contextmanager
def record_action(session: Session, action_type: ActionType) -> Iterator[RecordedAction]:
    """Reports the changes of the block as one action of a user, then commits the session.

    The block names the objects that it touches on the yielded action:

        with changes.record_action(session=session, action_type=...) as action:
            action.will_change(entity_type=EntityType.ANNOTATION, entity_ids=annotation_ids)
            ...  # Update or delete the annotations.

    A service function, or other code that combines services, opens the block. Resolvers do not,
    because they also make changes that are not reported. A block inside another block with the
    same session joins its action: the outer block gives the action type and commits.

    Leave no half-done write at the end of the block. If a resolver commits a delete and then
    inserts the row again, commit the insert in the block too. The recorder runs after the block,
    and its error rolls back the changes that are not committed.

    Enter and leave the block in the same thread or task. A sync FastAPI dependency with `yield`
    does not do that.

    Args:
        session: The session of the writes.
        action_type: The kind of action.

    Raises:
        RuntimeError: If no entry point set the action context.
    """
    active_action = _active_action.get()
    if active_action is not None and active_action.session is session:
        yield active_action.action
        return

    recorder = action_context.current_action_context().recorder
    with recorder.record_action(session=session, action_type=action_type) as action:
        token = _active_action.set(_ActiveAction(session=session, action=action))
        try:
            yield action
        finally:
            _active_action.reset(token)
    session.commit()
