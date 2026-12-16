"""Tests for the action context of the change log."""

import contextvars
from uuid import UUID

from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext, ChangeSource

_USER_ID = UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b")


def test_current_action_context__none_without_context() -> None:
    assert contextvars.Context().run(action_context.current_action_context) is None


def test_set_action_context() -> None:
    context = ActionContext(source=ChangeSource.UI, actor_user_id=_USER_ID, name="create_caption")

    def _set_and_read() -> ActionContext | None:
        action_context.set_action_context(context=context)
        return action_context.current_action_context()

    assert contextvars.Context().run(_set_and_read) == context
