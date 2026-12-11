"""Tests for the action context of the change log."""

import contextvars
from uuid import UUID

import pytest

from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext, ChangeSource


def test_current_action_context__raises_without_context() -> None:
    empty_context = contextvars.Context()

    with pytest.raises(RuntimeError, match="No action context is set"):
        empty_context.run(action_context.current_action_context)


def test_use_action_context() -> None:
    context = ActionContext(
        source=ChangeSource.OPERATOR, actor_user_id=UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b")
    )

    def _use_and_leave() -> None:
        with action_context.use_action_context(context=context):
            assert action_context.current_action_context() == context
        with pytest.raises(RuntimeError, match="No action context is set"):
            action_context.current_action_context()

    contextvars.Context().run(_use_and_leave)
