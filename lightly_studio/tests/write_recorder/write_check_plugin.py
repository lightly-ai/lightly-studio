"""A pytest plugin that checks that each API request names the objects that it writes.

With the option `--check-recorded-writes`, the plugin reads the annotations and captions before and
after each request of a `TestClient`, except GET, HEAD and OPTIONS requests. The test fails if:
- The request changes, creates or deletes one outside a `record_writes` block that names it. A
  block does not count if it raises or if its recorder raises, because nothing is recorded then.
- A block names an object in `will_change` or `will_delete` after the request changed it.
- A block uses the wrong method: `will_change` for an object that it deletes, `will_delete` for an
  object that it changes and keeps, `did_create` for an object that existed before the block, or
  no `did_create` for an object that it creates.

The writes of the test setup are not requests, so the plugin does not check them. Interpolated
cuboids are not checked, because the writes do not name the cuboids that an interpolation creates.
The routes in `EXEMPT_ROUTES` are not checked.

The check does not see these writes:
- Writes that do not come from a `TestClient` request, for example from the Python SDK.
- Writes of a GET, HEAD or OPTIONS request.
- Updates and deletes of a route whose tests make no annotations or captions before the request.
- Writes that the request does not commit before the response.
- Writes of a background job that run between two requests.
- Writes of a request whose handler raises an error that the `TestClient` passes to the test.
- Writes in a test that does not use the `_db_engine` fixture.
"""

from __future__ import annotations

import contextlib
import itertools
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import httpx
import pytest
import sqlalchemy
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import class_mapper
from sqlmodel import Session, SQLModel
from typing_extensions import override

from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.utils import batching
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_tables import ENTITY_TABLES
from lightly_studio.write_recorder.entity_type import EntityType
from lightly_studio.write_recorder.recorder import IdLookup, RecordedWrites, WriteRecorder
from tests.write_recorder import helpers

CHECK_OPTION = "--check-recorded-writes"

# Routes that write annotations or captions without naming them, by method and path template.
EXEMPT_ROUTES: dict[tuple[str, str], str] = {
    ("POST", "/api/collections/{collection_id}/deep-copy"): (
        "A deep copy creates a new dataset, whose objects have no earlier writes to record."
    ),
    ("DELETE", "/api/collections/{collection_id}/delete-dataset"): (
        "Deleting a dataset removes its samples and everything about them."
    ),
}

_READ_ONLY_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

_HOW_TO_FIX = (
    "To fix it, wrap each write in `record_writes`. Name an object with `will_change` before an"
    " update, with `will_delete` before a delete, and with `did_create` after a create. If the"
    " route must not be recorded, add it to `EXEMPT_ROUTES` in"
    " tests/write_recorder/write_check_plugin.py. To run the check, use"
    " `uv run pytest tests/api --check-recorded-writes`."
)


_Send = Callable[..., httpx.Response]
# Splits a query into queries that read only some objects, by the column of the object ID.
_Narrow = Callable[[sqlalchemy.Select[Any], sqlalchemy.Column[Any]], list[sqlalchemy.Select[Any]]]


@dataclass(frozen=True)
class _Snapshot:
    """The annotations and captions in the database at one time.

    Attributes:
        rows: The values of each row, by table name and the ID of the annotation or caption.
        entity_types: The type of each annotation and caption. Interpolated cuboids are not in
            it.
    """

    rows: dict[tuple[str, UUID], tuple[Any, ...]]
    entity_types: dict[UUID, EntityType]

    def only(self, object_ids: Collection[UUID]) -> _Snapshot:
        """Returns the part of the snapshot that has the given objects."""
        return _Snapshot(
            rows={
                row_key: values for row_key, values in self.rows.items() if row_key[1] in object_ids
            },
            entity_types={
                object_id: entity_type
                for object_id, entity_type in self.entity_types.items()
                if object_id in object_ids
            },
        )

    def ids_of(self, entity_type: EntityType) -> set[UUID]:
        """Returns the IDs of the objects of a type."""
        return {
            object_id
            for object_id, object_type in self.entity_types.items()
            if object_type == entity_type
        }

    def replace(self, object_ids: Collection[UUID], current: _Snapshot) -> _Snapshot:
        """Returns the snapshot with the given objects in their state in `current`."""
        others = self.only(object_ids={row_key[1] for row_key in self.rows} - set(object_ids))
        replaced = current.only(object_ids=object_ids)
        return _Snapshot(
            rows={**others.rows, **replaced.rows},
            entity_types={**others.entity_types, **replaced.entity_types},
        )


@dataclass
class _Problems:
    """The objects that the blocks of a request name in a wrong way, by type."""

    late_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    misnamed_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)


class _NamingRecorder(WriteRecorder):
    """Passes each block to another recorder and keeps the state that the blocks record.

    The other recorder is the one that the test set, so that the test still sees its actions.

    Attributes:
        inner: The recorder that records the blocks.
        recorded: The state before the request, with each named object in its state at the end of
            the last block that named it. A later difference is a write that no block records.
        problems: The wrong names of the blocks that ended without an error.
    """

    def __init__(self, inner: WriteRecorder, before: _Snapshot) -> None:
        self.inner = inner
        self.recorded = before
        self.problems = _Problems()

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        # The queries do not flush the new objects of the session on their own.
        session.flush()
        existing = _read_all(session=session)
        with self.inner.record(session=session, action_type=action_type) as writes:
            naming_writes = _NamingWrites(writes=writes, session=session, recorded=self.recorded)
            yield naming_writes
        # Nothing is recorded if the block or the inner recorder raises, so only this path counts.
        self._keep(naming_writes=naming_writes, existing=existing)

    def _keep(self, naming_writes: _NamingWrites, existing: _Snapshot) -> None:
        """Keeps the state of the objects that the block named, and the wrong names.

        Args:
            naming_writes: The names of the block.
            existing: The objects that existed when the block started.
        """
        for entity_type, late_ids in naming_writes.late_ids.items():
            self.problems.late_ids.setdefault(entity_type, set()).update(late_ids)
        for entity_type in EntityType:
            changed_ids = naming_writes.changed_ids.get(entity_type, set())
            deleted_ids = naming_writes.deleted_ids.get(entity_type, set())
            created_ids = naming_writes.created_ids.get(entity_type, set())
            before = self.recorded.ids_of(entity_type=entity_type)
            # The request created these objects before the block, and no block named them. A name
            # in this block does not record the create.
            unnamed_ids = existing.ids_of(entity_type=entity_type) - before
            named_ids = (changed_ids | deleted_ids | created_ids) - unnamed_ids
            if not named_ids:
                continue
            current = _read_objects(session=naming_writes.session, object_ids=named_ids)
            after = current.ids_of(entity_type=entity_type)
            kept_ids = (deleted_ids - changed_ids) & before & after
            updated_ids = _find_changed_ids(
                before=self.recorded.only(object_ids=kept_ids),
                after=current.only(object_ids=kept_ids),
            ).get(entity_type, set())
            misnamed_ids = (
                ((changed_ids - deleted_ids) & before - after)
                | updated_ids
                | (created_ids & before)
                | (named_ids & after - before - created_ids)
            )
            if misnamed_ids:
                self.problems.misnamed_ids.setdefault(entity_type, set()).update(misnamed_ids)
            self.recorded = self.recorded.replace(
                object_ids=named_ids & (before | after), current=current
            )


@dataclass
class _NamingWrites(RecordedWrites):
    """Passes the names of a block to the writes of another recorder and keeps them.

    Attributes:
        writes: The writes of the other recorder.
        session: The session of the block. It sees the writes that are not committed yet.
        recorded: The state of the objects before the block.
        changed_ids: The IDs that the block named in `will_change`, by type.
        deleted_ids: The IDs that the block named in `will_delete`, by type.
        created_ids: The IDs that the block named in `did_create`, by type.
        late_ids: The IDs that differed from `recorded` when the block first named them, by type.
    """

    writes: RecordedWrites
    session: Session
    recorded: _Snapshot
    changed_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    deleted_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    created_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)
    late_ids: dict[EntityType, set[UUID]] = field(default_factory=dict)

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        ids = recorder.resolve_ids(entity_ids=entity_ids)
        self._find_late_ids(entity_type=entity_type, entity_ids=ids)
        self.changed_ids.setdefault(entity_type, set()).update(ids)
        self.writes.will_change(entity_type=entity_type, entity_ids=ids)

    @override
    def will_delete(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        ids = recorder.resolve_ids(entity_ids=entity_ids)
        self._find_late_ids(entity_type=entity_type, entity_ids=ids)
        self.deleted_ids.setdefault(entity_type, set()).update(ids)
        self.writes.will_delete(entity_type=entity_type, entity_ids=ids)

    @override
    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        self.created_ids.setdefault(entity_type, set()).update(entity_ids)
        self.writes.did_create(entity_type=entity_type, entity_ids=entity_ids)

    def _find_late_ids(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Keeps the IDs whose objects changed before the first name.

        Only an object that existed before the block can be late. An object that the block created
        has no earlier state to lose, so the block can name it before `did_create`.
        """
        first_named_ids = (
            set(entity_ids)
            - self.changed_ids.get(entity_type, set())
            - self.deleted_ids.get(entity_type, set())
        )
        before = self.recorded.only(
            object_ids=first_named_ids & self.recorded.ids_of(entity_type=entity_type)
        )
        changed_ids = _find_changed_ids(
            before=before,
            after=_read_objects(session=self.session, object_ids=before.entity_types),
        )
        self.late_ids.setdefault(entity_type, set()).update(changed_ids.get(entity_type, set()))


def pytest_addoption(parser: pytest.Parser) -> None:
    """Adds the option that turns the check on."""
    parser.addoption(
        CHECK_OPTION,
        action="store_true",
        default=False,
        help="Fail a test if an API request writes annotations or captions that it does not name.",
    )


@pytest.fixture(autouse=True)
def _check_recorded_writes(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Checks each request of a test that uses the database, if the option is on.

    A test uses the database if it uses the `_db_engine` fixture of `tests/conftest.py`.
    """
    uses_database = "_db_engine" in request.fixturenames
    if not (request.config.getoption(CHECK_OPTION) and uses_database):
        yield
        return
    db_engine: DatabaseEngine = request.getfixturevalue("_db_engine")
    reader = _create_reader(db_engine=db_engine)
    monkeypatch.setattr(TestClient, "send", _checked(send=TestClient.send, reader=reader))
    yield
    reader.dispose()


def _create_reader(db_engine: DatabaseEngine) -> Engine:
    """Creates an engine with its own connection to the database of the test.

    The connection sees only committed data. The engine of the test has one connection, which the
    reader must not share: closing a shared connection rolls back the open writes of the test.
    """
    test_engine = db_engine.get_persistent_session().get_bind()
    assert isinstance(test_engine, Engine)
    return sqlalchemy.create_engine(url=test_engine.url, pool=test_engine.pool.recreate())


def _checked(send: _Send, reader: Engine) -> _Send:
    """Wraps `TestClient.send` so that each request must name the objects that it writes."""

    # The name `request` matches `httpx.Client.send`, because callers can pass it by keyword.
    def checked_send(client: TestClient, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        if request.method in _READ_ONLY_METHODS or _is_exempt(request=request):
            return send(client, request, **kwargs)
        before = _read_committed_snapshot(reader=reader)
        naming_recorder = _NamingRecorder(inner=recorder.get_recorder(), before=before)
        with helpers.use_recorder(write_recorder=naming_recorder):
            response = send(client, request, **kwargs)
        unnamed_ids = _find_changed_ids(
            before=naming_recorder.recorded, after=_read_committed_snapshot(reader=reader)
        )
        problems = _describe(unnamed_ids=unnamed_ids, problems=naming_recorder.problems)
        if problems:
            route = f"{request.method} {request.url.path}"
            pytest.fail("\n".join([*(f"{route} {problem}" for problem in problems), _HOW_TO_FIX]))
        return response

    return checked_send


def _read_committed_snapshot(reader: Engine) -> _Snapshot:
    with Session(reader) as session:
        return _read_all(session=session)


def _read_all(session: Session) -> _Snapshot:
    return _read(session=session, narrow=lambda query, _: [query])


def _read_objects(session: Session, object_ids: Collection[UUID]) -> _Snapshot:
    """Reads the given objects, with the writes that the session did not commit yet."""
    # The queries do not flush the changed objects of the session on their own.
    session.flush()
    batches = list(batching.batched(items=object_ids))
    return _read(
        session=session,
        narrow=lambda query, id_column: [query.where(id_column.in_(batch)) for batch in batches],
    )


def _read(session: Session, narrow: _Narrow) -> _Snapshot:
    """Reads the annotations and captions with the queries that `narrow` returns."""
    # Annotations and captions share the temporal span table, so it is read once.
    table_classes: list[type[SQLModel]] = [
        *dict.fromkeys(itertools.chain.from_iterable(ENTITY_TABLES.values())),
        Cuboid3DAnnotationTable,
    ]
    tables = [_table_of(table_class=table_class) for table_class in table_classes]
    rows = {
        (table.name, object_id): tuple(values)
        for table in tables
        for query in narrow(sqlalchemy.select(_id_of(table), table), _id_of(table))
        for object_id, *values in session.execute(query)
    }
    entity_types = {
        object_id: entity_type
        for entity_type, (base_table_class, *_) in ENTITY_TABLES.items()
        for table_name, object_id in rows
        if table_name == _table_of(table_class=base_table_class).name
    }
    cuboids = _table_of(table_class=Cuboid3DAnnotationTable)
    interpolated_ids = {
        object_id
        for query in narrow(
            sqlalchemy.select(_id_of(cuboids)).where(cuboids.c.interpolated), _id_of(cuboids)
        )
        for (object_id,) in session.execute(query)
    }
    return _Snapshot(
        rows=rows,
        entity_types={
            object_id: entity_type
            for object_id, entity_type in entity_types.items()
            if object_id not in interpolated_ids
        },
    )


def _id_of(table: sqlalchemy.Table) -> sqlalchemy.Column[Any]:
    (primary_key,) = table.primary_key.columns
    return primary_key


def _table_of(table_class: type[SQLModel]) -> sqlalchemy.Table:
    table = class_mapper(table_class).local_table
    assert isinstance(table, sqlalchemy.Table)
    return table


def _find_changed_ids(before: _Snapshot, after: _Snapshot) -> dict[EntityType, set[UUID]]:
    """Returns the IDs of the objects whose rows differ, by type."""
    # A row whose owner is neither an annotation nor a caption is not checked.
    entity_types = {**before.entity_types, **after.entity_types}
    changed_ids: dict[EntityType, set[UUID]] = {}
    for row_key in before.rows.keys() | after.rows.keys():
        if before.rows.get(row_key) == after.rows.get(row_key):
            continue
        _, object_id = row_key
        entity_type = entity_types.get(object_id)
        if entity_type is not None:
            changed_ids.setdefault(entity_type, set()).add(object_id)
    return changed_ids


def _describe(unnamed_ids: dict[EntityType, set[UUID]], problems: _Problems) -> list[str]:
    descriptions = {
        "writes objects that it does not name": unnamed_ids,
        "names objects after it writes them": problems.late_ids,
        "names objects with the wrong method": problems.misnamed_ids,
    }
    return [
        f"{description}: {_list(object_ids=object_ids)}"
        for description, object_ids in descriptions.items()
        if any(object_ids.values())
    ]


def _list(object_ids: dict[EntityType, set[UUID]]) -> str:
    return "; ".join(
        f"{entity_type.value} {', '.join(sorted(str(object_id) for object_id in ids))}"
        for entity_type, ids in sorted(object_ids.items())
        if ids
    )


def _is_exempt(request: httpx.Request) -> bool:
    return any(
        method == request.method and _matches(path_template=path_template, path=request.url.path)
        for method, path_template in EXEMPT_ROUTES
    )


def _matches(path_template: str, path: str) -> bool:
    template_parts = path_template.split("/")
    path_parts = path.split("/")
    return len(template_parts) == len(path_parts) and all(
        template_part == path_part or _is_parameter(path_part=template_part)
        for template_part, path_part in zip(template_parts, path_parts)
    )


def _is_parameter(path_part: str) -> bool:
    return path_part.startswith("{") and path_part.endswith("}")
