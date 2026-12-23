"""A pytest plugin that fails a test if an API request writes something that it does not name.

With the option `--check-recorded-writes`, the plugin compares the annotations and captions before
and after each request of a `TestClient`. A request must name each one that it writes in a
`record_writes` block, and name it before the write.

The plugin does not see writes outside a `TestClient` request, for example from the Python SDK, and
writes that the request does not commit. It counts test setup that is not committed as a write of
the request.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable, Collection, Iterator
from typing import Any
from uuid import UUID

import httpx
import pytest
import sqlalchemy
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import class_mapper
from sqlmodel import Session, SQLModel, col, select
from typing_extensions import override

from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_tables import ENTITY_TABLES
from lightly_studio.write_recorder.entity_type import EntityType
from lightly_studio.write_recorder.recorder import IdLookup, RecordedWrites, WriteRecorder
from tests.write_recorder import helpers

CHECK_OPTION = "--check-recorded-writes"

# A deep copy creates a new dataset, and a dataset delete removes everything about its samples.
_EXEMPT_REQUESTS = re.compile(
    r"POST /api/collections/[^/]+/deep-copy|DELETE /api/collections/[^/]+/delete-dataset"
)
# The check reads whole tables around each request, so a test with many rows would be slow.
_MAX_ROWS = 1_000
_READ_ONLY_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_HOW_TO_FIX = (
    "Wrap the write in `record_writes`. Call `will_change` or `will_delete` before the write, or"
    " `did_create` after a create. To run the check, use"
    " `uv run pytest tests/api --check-recorded-writes`."
)

# The rows of each annotation and caption, by table name.
_States = dict[UUID, dict[str, tuple[Any, ...]]]
_Send = Callable[..., httpx.Response]


class _NamingRecorder(WriteRecorder):
    """Passes each block to the recorder of the test and keeps the IDs that the blocks name."""

    def __init__(self, inner: WriteRecorder, before: _States) -> None:
        self.inner = inner
        self.before = before
        self.named_ids: set[UUID] = set()
        self.late_ids: set[UUID] = set()

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        with self.inner.record(session=session, action_type=action_type) as writes:
            naming_writes = _NamingWrites(writes=writes, session=session, request=self)
            yield naming_writes
        # Nothing is recorded if the block or the inner recorder raises, so the names do not count.
        self.named_ids |= naming_writes.named_ids


class _NamingWrites(RecordedWrites):
    def __init__(self, writes: RecordedWrites, session: Session, request: _NamingRecorder) -> None:
        self.writes = writes
        self.session = session
        self.request = request
        self.named_ids: set[UUID] = set()

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        ids = recorder.resolve_ids(entity_ids=entity_ids)
        self._name_before_write(ids=ids)
        self.writes.will_change(entity_type=entity_type, entity_ids=ids)

    @override
    def will_delete(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        ids = recorder.resolve_ids(entity_ids=entity_ids)
        self._name_before_write(ids=ids)
        self.writes.will_delete(entity_type=entity_type, entity_ids=ids)

    @override
    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        self.named_ids.update(entity_ids)
        self.writes.did_create(entity_type=entity_type, entity_ids=entity_ids)

    def _name_before_write(self, ids: Collection[UUID]) -> None:
        """Keeps the IDs, and finds the objects that the request changed before it named them."""
        first_named_ids = set(ids) - self.named_ids - self.request.named_ids
        # The query does not flush the changed objects of the session on its own.
        self.session.flush()
        changed_ids = _changed_ids(before=self.request.before, after=_read(session=self.session))
        self.request.late_ids |= first_named_ids & changed_ids & self.request.before.keys()
        self.named_ids.update(ids)


def pytest_addoption(parser: pytest.Parser) -> None:
    """Adds the option that turns the check on."""
    parser.addoption(CHECK_OPTION, action="store_true", help="Fail requests with unnamed writes.")


@pytest.fixture(autouse=True)
def _check_recorded_writes(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Checks each request of a test that uses the database, if the option is on."""
    if not (request.config.getoption(CHECK_OPTION) and "_db_engine" in request.fixturenames):
        yield
        return
    reader = _create_reader(db_engine=request.getfixturevalue("_db_engine"))
    monkeypatch.setattr(TestClient, "send", _checked(send=TestClient.send, reader=reader))
    yield
    reader.dispose()


def _create_reader(db_engine: DatabaseEngine) -> Engine:
    """Creates an engine with its own connection, which sees only committed data.

    The engine of the test has one connection. To share it would roll back open writes of the test.
    """
    test_engine = db_engine.get_persistent_session().get_bind()
    assert isinstance(test_engine, Engine)
    return sqlalchemy.create_engine(url=test_engine.url, pool=test_engine.pool.recreate())


def _checked(send: _Send, reader: Engine) -> _Send:
    """Wraps `TestClient.send` so that each request must name what it writes."""

    # The name `request` matches `httpx.Client.send`, because callers can pass it by keyword.
    def checked_send(client: TestClient, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        route = f"{request.method} {request.url.path}"
        if request.method in _READ_ONLY_METHODS or _EXEMPT_REQUESTS.fullmatch(route):
            return send(client, request, **kwargs)
        with Session(reader) as session:
            before = _read(session=session)
        naming_recorder = _NamingRecorder(inner=recorder.get_recorder(), before=before)
        with helpers.use_recorder(write_recorder=naming_recorder):
            response = send(client, request, **kwargs)
        with Session(reader) as session:
            after = _read(session=session)
        unnamed_ids = _changed_ids(before=before, after=after) - naming_recorder.named_ids
        if unnamed_ids:
            problem = f"writes objects that it does not name: {unnamed_ids}"
            pytest.fail(f"{route} {problem}. {_HOW_TO_FIX}")
        late_ids = naming_recorder.late_ids
        if late_ids:
            pytest.fail(f"{route} names objects after it writes them: {late_ids}. {_HOW_TO_FIX}")
        return response

    return checked_send


def _changed_ids(before: _States, after: _States) -> set[UUID]:
    return {
        object_id
        for object_id in before.keys() | after.keys()
        if before.get(object_id) != after.get(object_id)
    }


def _read(session: Session) -> _States:
    """Reads the rows of all annotations and captions, except interpolated cuboids.

    The writes do not name the cuboids that an interpolation creates.
    """
    interpolated_ids = set(
        session.exec(
            select(Cuboid3DAnnotationTable.sample_id).where(
                col(Cuboid3DAnnotationTable.interpolated)
            )
        )
    )
    states: _States = {}
    for base_table, *other_tables in ENTITY_TABLES.values():
        own_states: _States = {
            object_id: {base_table.__name__: values}
            for object_id, values in _read_rows(session=session, table_class=base_table)
            if object_id not in interpolated_ids
        }
        tables: list[type[SQLModel]] = [*other_tables, Cuboid3DAnnotationTable]
        for table_class in tables:
            for object_id, values in _read_rows(session=session, table_class=table_class):
                if object_id in own_states:
                    own_states[object_id][table_class.__name__] = values
        states |= own_states
    return states


def _read_rows(
    session: Session, table_class: type[SQLModel]
) -> Iterator[tuple[UUID, tuple[Any, ...]]]:
    table = class_mapper(table_class).local_table
    rows = session.execute(sqlalchemy.select(table).limit(_MAX_ROWS + 1)).all()
    if len(rows) > _MAX_ROWS:
        pytest.fail(
            f"`{CHECK_OPTION}` reads at most {_MAX_ROWS} rows of a table, and"
            f" `{table_class.__tablename__}` has more. Create fewer rows in the test."
        )
    for row in rows:
        yield row.sample_id, tuple(row)
