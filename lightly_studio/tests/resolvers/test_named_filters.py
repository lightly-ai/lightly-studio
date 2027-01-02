"""Tests for the named filters registry."""

from __future__ import annotations

import contextvars
from collections.abc import Sequence

import pytest
from sqlalchemy import ColumnElement, literal

from lightly_studio.errors import NamedFilterError
from lightly_studio.resolvers import named_filters


def test_set_active() -> None:
    def _set_and_build() -> None:
        named_filters.set_active(filters={"parity": _parity})
        assert named_filters.build_condition(name="parity", values=["even"]) is not None

    contextvars.Context().run(_set_and_build)

    # The filters do not leak out of the context that set them.
    with pytest.raises(NamedFilterError, match="no filter with the name 'parity'"):
        named_filters.build_condition(name="parity", values=["even"])


def test_activate() -> None:
    with named_filters.activate(filters={"parity": _parity}):
        assert named_filters.build_condition(name="parity", values=["even"]) is not None

    with pytest.raises(NamedFilterError, match="no filter with the name 'parity'"):
        named_filters.build_condition(name="parity", values=["even"])


def test_activate__nested() -> None:
    with named_filters.activate(filters={"parity": _parity}):
        with (
            named_filters.activate(filters={"other": _parity}),
            pytest.raises(NamedFilterError, match="no filter with the name 'parity'"),
        ):
            named_filters.build_condition(name="parity", values=["even"])
        assert named_filters.build_condition(name="parity", values=["even"]) is not None


def test_activate__restores_after_an_error() -> None:
    with named_filters.activate(filters={"parity": _parity}):
        with (
            pytest.raises(ValueError, match="job failed"),
            named_filters.activate(filters={"other": _parity}),
        ):
            raise ValueError("job failed")
        assert named_filters.build_condition(name="parity", values=["even"]) is not None


def test_build_condition__empty_values() -> None:
    with named_filters.activate(filters={"parity": _parity}):
        assert named_filters.build_condition(name="parity", values=[]) is None


@pytest.mark.parametrize("values", [["even"], []])
def test_build_condition__unknown_name(values: list[str]) -> None:
    with (
        named_filters.activate(filters={"parity": _parity}),
        pytest.raises(NamedFilterError, match="no filter with the name 'color'"),
    ):
        named_filters.build_condition(name="color", values=values)


def test_build_condition__refused_value() -> None:
    with (
        named_filters.activate(filters={"parity": _parity}),
        pytest.raises(NamedFilterError, match="Unknown parity 'blue'"),
    ):
        named_filters.build_condition(name="parity", values=["even", "blue"])


def _parity(values: Sequence[str]) -> ColumnElement[bool]:
    for value in values:
        if value not in ("even", "odd"):
            raise NamedFilterError(f"Unknown parity '{value}'.")
    return literal(True)
