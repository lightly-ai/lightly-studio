"""Tests for the action context of the change log."""

from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext
from lightly_studio.models.change_log import ChangeSource


def test_current_action_context__default_is_system() -> None:
    assert action_context.current_action_context() == ActionContext(source=ChangeSource.SYSTEM)


def test_use_action_context() -> None:
    context = ActionContext(source=ChangeSource.OPERATOR, actor_email="ana@example.com")

    with action_context.use_action_context(context=context):
        assert action_context.current_action_context() == context

    assert action_context.current_action_context().source == ChangeSource.SYSTEM
