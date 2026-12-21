"""Grid filters that another build registers by name.

`SampleFilter.named_filters` holds filter names and the chosen values. The registered function of a
name builds the SQL condition. The active filters are in a context variable, so two apps in one
process do not share them. Code that runs without active filters refuses every name.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextvars import ContextVar
from types import MappingProxyType

from sqlalchemy import ColumnElement

from lightly_studio.errors import NamedFilterError

NamedFilter = Callable[[Sequence[str]], ColumnElement[bool]]
"""Gets the chosen values, at least one, and returns a condition on `SampleTable.sample_id`.

It raises `NamedFilterError` to refuse a value. The condition runs inside the grid queries, so a
slow condition makes the grid slow. Use `EXISTS`, not `NOT IN`.

An `EXISTS` on a table that the grid query also reads, for example the image table, must name its
correlation with `.correlate(SampleTable)`. Without it, SQLAlchemy raises `InvalidRequestError`.
"""

_active_filters: ContextVar[Mapping[str, NamedFilter]] = ContextVar(
    "named_filters", default=MappingProxyType({})
)


def set_active(filters: Mapping[str, NamedFilter]) -> None:
    """Sets the filters for the rest of the current task or thread context.

    Use it once per request: each request has its own context, so there is nothing to restore.
    """
    _active_filters.set(filters)


@contextlib.contextmanager
def activate(filters: Mapping[str, NamedFilter]) -> Iterator[None]:
    """Sets the filters in the block, and restores the previous filters after it.

    Use it in a process that runs jobs without `create_app`, and in tests.
    """
    token = _active_filters.set(filters)
    try:
        yield
    finally:
        _active_filters.reset(token)


def build_condition(name: str, values: Sequence[str]) -> ColumnElement[bool] | None:
    """Builds the condition of a named filter.

    Args:
        name: The name of the filter.
        values: The chosen values.

    Returns:
        The condition on `SampleTable.sample_id`, or None if there are no values.

    Raises:
        NamedFilterError: If no filter has this name, also without values, or if the filter
            refuses a value.
    """
    named_filter = _active_filters.get().get(name)
    if named_filter is None:
        raise NamedFilterError(f"There is no filter with the name '{name}'.")
    if not values:
        return None
    return named_filter(values)
