"""Dialect-aware bulk ``INSERT`` that ignores rows conflicting with existing keys.

Uses PostgreSQL ``ON CONFLICT DO NOTHING`` and DuckDB/SQLite ``OR IGNORE``. The
``values``-based variant batches client-side rows to stay under PostgreSQL's
bind-parameter cap; the ``from_select`` variant is a single server-side statement
with no client-side rows and so needs no batching.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import sqlalchemy
from sqlalchemy import Insert, Select, insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import Session, SQLModel

from lightly_studio.utils import batching


def insert_ignoring_conflicts(
    session: Session,
    table: type[SQLModel],
    rows: Sequence[Mapping[str, Any]],
) -> int:
    """Bulk-insert ``rows`` (column-to-value mappings) into ``table`` in batches.

    Skips rows colliding with a unique or primary-key constraint, so deduplicate in the
    caller where needed. Does not commit or flush; the caller owns the transaction.
    No-op for empty ``rows``.

    Returns:
        The number of inserted rows, without the skipped rows.
    """
    if not rows:
        return 0

    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind is not None else None
    primary_key = sqlalchemy.inspect(table, raiseerr=True).primary_key
    inserted_count = 0
    for batch in batching.batched(items=rows):
        statement: Insert
        if dialect_name == "postgresql":
            statement = pg_insert(table).values(batch).on_conflict_do_nothing()
        else:  # DuckDB and SQLite
            statement = insert(table).values(batch).prefix_with("OR IGNORE")
        # PostgreSQL reports no row count for this statement, so count the returned keys.
        inserted_count += len(session.exec(statement.returning(*primary_key)).all())
    return inserted_count


def insert_from_select_ignoring_conflicts(
    session: Session,
    table: type[SQLModel],
    columns: Sequence[str],
    select_stmt: Select[Any],
) -> None:
    """Insert the rows produced by ``select_stmt`` into ``table``'s ``columns``.

    Runs as one ``INSERT … SELECT``, so the database constructs and inserts the rows
    itself. Unlike ``insert_ignoring_conflicts``, no rows are sent from Python, so
    the count is not bound by PostgreSQL's bind-parameter cap and no batching is
    needed.

    ``columns`` are matched to the select's output columns by position. Rows
    colliding with a unique or primary-key constraint are skipped. Does not commit
    or flush; the caller owns the transaction.
    """
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind is not None else None
    if dialect_name == "postgresql":
        session.exec(pg_insert(table).from_select(columns, select_stmt).on_conflict_do_nothing())
    else:  # DuckDB and SQLite
        session.exec(insert(table).from_select(columns, select_stmt).prefix_with("OR IGNORE"))
