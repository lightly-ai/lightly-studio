"""Tests for the action context of the change log."""

import contextvars

import pytest

from lightly_studio.change_log import action_context


def test_current_action_context__raises_without_context() -> None:
    empty_context = contextvars.Context()

    with pytest.raises(RuntimeError, match="No action context is set"):
        empty_context.run(action_context.current_action_context)
