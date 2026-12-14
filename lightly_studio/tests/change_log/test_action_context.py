"""Tests for the action context of the change log."""

import contextvars
from uuid import UUID

import pytest

from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.change_log.recorder import NoRecorder

_RECORDER = NoRecorder()


class TestActionContext:
    def test_with_source(self) -> None:
        context = ActionContext(
            source=ChangeSource.UI,
            actor_user_id=UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b"),
            recorder=_RECORDER,
        )

        assert context.with_source(source=ChangeSource.OPERATOR) == ActionContext(
            source=ChangeSource.OPERATOR,
            actor_user_id=UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b"),
            recorder=_RECORDER,
        )

    def test_activate(self) -> None:
        context = ActionContext(
            source=ChangeSource.OPERATOR,
            actor_user_id=UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b"),
            recorder=_RECORDER,
        )

        def _activate_and_leave() -> None:
            with context.activate():
                assert action_context.current_action_context() == context
            with pytest.raises(RuntimeError, match="No action context is set"):
                action_context.current_action_context()

        contextvars.Context().run(_activate_and_leave)

    def test_activate__nested(self) -> None:
        outer = ActionContext(
            source=ChangeSource.UI,
            actor_user_id=UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b"),
            recorder=_RECORDER,
        )
        inner = outer.with_source(source=ChangeSource.OPERATOR)

        def _nest() -> None:
            with outer.activate():
                with inner.activate():
                    assert action_context.current_action_context() == inner
                assert action_context.current_action_context() == outer

        contextvars.Context().run(_nest)

    def test_activate__restores_after_an_error(self) -> None:
        outer = ActionContext(
            source=ChangeSource.UI,
            actor_user_id=UUID("0b6f3c1e-8f2a-4d4b-9a51-3c2e7d9f1a6b"),
            recorder=_RECORDER,
        )
        inner = outer.with_source(source=ChangeSource.OPERATOR)

        def _fail_inside() -> None:
            with outer.activate():
                with pytest.raises(ValueError, match="operator failed"), inner.activate():
                    raise ValueError("operator failed")
                assert action_context.current_action_context() == outer

        contextvars.Context().run(_fail_inside)


def test_current_action_context__raises_without_context() -> None:
    empty_context = contextvars.Context()

    with pytest.raises(RuntimeError, match="No action context is set"):
        empty_context.run(action_context.current_action_context)
