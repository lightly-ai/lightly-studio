"""Fixtures for the tests of the annotations service."""

import pytest


@pytest.fixture(autouse=True)
def _action_context(ui_action_context: None) -> None:
    """Sets the action context, as the API request of the sample page does."""
