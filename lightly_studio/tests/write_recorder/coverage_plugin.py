"""A pytest plugin that checks that each API request names the objects that it writes.

With the option `--check-recorded-writes`, the plugin reads the annotations and captions before and
after each request of a `TestClient`, except GET, HEAD and OPTIONS requests. The test fails if the
request changes, creates or deletes one that no `record_writes` block of the request names. The
names of a block that raises do not count, because a recorder keeps nothing of that block. The test
also fails if a block names an object in `will_change` or `will_delete` after the request already
changed it. The writes of the test setup are not requests, so the plugin does not check them.
Cuboids are not checked, because the writes do not name the cuboids that an interpolation creates.
The routes in `EXEMPT_ROUTES` are not checked.

The check does not see these writes:
- Writes that do not come from a `TestClient` request, for example from the Python SDK.
- Writes of a GET, HEAD or OPTIONS request.
- Updates and deletes of a route whose tests make no annotations or captions before the request.
- Writes that the request does not commit before the response.
- Writes of a background job that run between two requests.
- Writes in a test that does not use the `_db_engine` fixture.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import pytest
import sqlalchemy
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import class_mapper
from sqlmodel import Session, SQLModel, select
from typing_extensions import override

from lightly_studio.database.db_manager import DatabaseEngine
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.caption import CaptionTable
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
    " tests/write_recorder/coverage_plugin.py."
)


_Send = Callable[..., httpx.Response]


@dataclass(frozen=True)
class _Snapshot:
    """The annotations and captions in the database at one time.

    Attributes:
        rows: The values of each row, by table name and the ID of the annotation or caption.
        entity_types: The type of each annotation and caption. Cuboids are not in it.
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


class _NamingRecorder(WriteRecorder):
    """Passes each block to another recorder and keeps the IDs that the blocks name.

    The other recorder is the one that the test set, so that the test still sees its actions.

    Attributes:
        inner: The recorder that records the blocks.
        named_ids: The IDs that the blocks named, by type.
        late_ids: The IDs that a block named in `will_change` or `will_delete` after the request
            changed them, by type.
    """

    def __init__(self, inner: WriteRecorder, before: _Snapshot) -> None:
        self.inner = inner
        self.named_ids: dict[EntityType, set[UUID]] = {}
        self.late_ids: dict[EntityType, set[UUID]] = {}
        self._before = before

    @override
    @contextlib.contextmanager
    def record(self, session: Session, action_type: ActionType) -> Iterator[RecordedWrites]:
        named_ids_before_block = {
            entity_type: set(ids) for entity_type, ids in self.named_ids.items()
        }
        try:
            with self.inner.record(session=session, action_type=action_type) as writes:
                yield _NamingWrites(writes=writes, session=session, naming_recorder=self)
        except BaseException:
            # A recorder keeps nothing of a block that raises, so its names do not count.
            self.named_ids = named_ids_before_block
            raise

    def name_before_write(
        self, session: Session, entity_type: EntityType, entity_ids: Collection[UUID]
    ) -> None:
        """Keeps the IDs. An ID that changed before its first name is also kept as late.

        Only an object that existed before the request can be late. An object that the request
        created has no earlier state to lose, so a block can name it before `did_create`.

        The session is the session of the writes, so the read sees the writes that the request
        did not commit yet.
        """
        new_ids = set(entity_ids) - self.named_ids.get(entity_type, set())
        before = self._before.only(object_ids=new_ids)
        existing_ids = {object_id for _, object_id in before.rows}
        if existing_ids:
            changed_ids = _find_changed_ids(
                before=before,
                after=_read_snapshot(session=session, object_ids=list(existing_ids)),
            )
            late_ids = changed_ids.get(entity_type, set())
            if late_ids:
                self.late_ids.setdefault(entity_type, set()).update(late_ids)
        self.name_after_write(entity_type=entity_type, entity_ids=entity_ids)

    def name_after_write(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        """Keeps the IDs."""
        self.named_ids.setdefault(entity_type, set()).update(entity_ids)


@dataclass
class _NamingWrites(RecordedWrites):
    """Passes the names to the writes of another recorder and to the naming recorder."""

    writes: RecordedWrites
    session: Session
    naming_recorder: _NamingRecorder

    @override
    def will_change(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        ids = recorder.resolve_ids(entity_ids=entity_ids)
        self.naming_recorder.name_before_write(
            session=self.session, entity_type=entity_type, entity_ids=ids
        )
        self.writes.will_change(entity_type=entity_type, entity_ids=ids)

    @override
    def will_delete(self, entity_type: EntityType, entity_ids: Collection[UUID] | IdLookup) -> None:
        ids = recorder.resolve_ids(entity_ids=entity_ids)
        self.naming_recorder.name_before_write(
            session=self.session, entity_type=entity_type, entity_ids=ids
        )
        self.writes.will_delete(entity_type=entity_type, entity_ids=ids)

    @override
    def did_create(self, entity_type: EntityType, entity_ids: Collection[UUID]) -> None:
        self.naming_recorder.name_after_write(entity_type=entity_type, entity_ids=entity_ids)
        self.writes.did_create(entity_type=entity_type, entity_ids=entity_ids)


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
        with helpers.use_recorder(naming_recorder):
            response = send(client, request, **kwargs)
        changed_ids = _find_changed_ids(
            before=before, after=_read_committed_snapshot(reader=reader)
        )
        unnamed_ids = _without(object_ids=changed_ids, removed_ids=naming_recorder.named_ids)
        if unnamed_ids or naming_recorder.late_ids:
            pytest.fail(
                _describe(
                    request=request, unnamed_ids=unnamed_ids, late_ids=naming_recorder.late_ids
                )
            )
        return response

    return checked_send


def _read_committed_snapshot(reader: Engine) -> _Snapshot:
    with Session(reader) as session:
        return _read_snapshot(session=session)


def _read_snapshot(session: Session, object_ids: Sequence[UUID] | None = None) -> _Snapshot:
    """Reads the annotations and captions, or only the rows of the given ones.

    With `object_ids`, the snapshot has no types. Compare it to a snapshot that has them.
    """
    if object_ids is not None:
        return _Snapshot(rows=_read_rows(session=session, object_ids=object_ids), entity_types={})
    return _Snapshot(
        rows=_read_rows(session=session, object_ids=None),
        entity_types=_read_entity_types(session=session),
    )


def _read_rows(
    session: Session, object_ids: Sequence[UUID] | None
) -> dict[tuple[str, UUID], tuple[Any, ...]]:
    # Annotations and captions share the temporal span table, so it is read once.
    tables = dict.fromkeys(
        _table_of(table_class=table_class)
        for table_classes in ENTITY_TABLES.values()
        for table_class in table_classes
    )
    rows: dict[tuple[str, UUID], tuple[Any, ...]] = {}
    for table in tables:
        (primary_key,) = table.primary_key.columns
        queries = (
            [sqlalchemy.select(primary_key, table)]
            if object_ids is None
            else [
                sqlalchemy.select(primary_key, table).where(primary_key.in_(batch))
                for batch in batching.batched(items=object_ids)
            ]
        )
        for query in queries:
            for object_id, *values in session.execute(query):
                rows[(table.name, object_id)] = tuple(values)
    return rows


def _table_of(table_class: type[SQLModel]) -> sqlalchemy.Table:
    table = class_mapper(table_class).local_table
    assert isinstance(table, sqlalchemy.Table)
    return table


def _read_entity_types(session: Session) -> dict[UUID, EntityType]:
    annotation_ids = session.exec(
        select(AnnotationBaseTable.sample_id).where(
            AnnotationBaseTable.annotation_type != AnnotationType.CUBOID_3D
        )
    ).all()
    caption_ids = session.exec(select(CaptionTable.sample_id)).all()
    return {
        **dict.fromkeys(annotation_ids, EntityType.ANNOTATION),
        **dict.fromkeys(caption_ids, EntityType.CAPTION),
    }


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


def _without(
    object_ids: dict[EntityType, set[UUID]], removed_ids: dict[EntityType, set[UUID]]
) -> dict[EntityType, set[UUID]]:
    remaining_ids = {
        entity_type: ids - removed_ids.get(entity_type, set())
        for entity_type, ids in object_ids.items()
    }
    return {entity_type: ids for entity_type, ids in remaining_ids.items() if ids}


def _describe(
    request: httpx.Request,
    unnamed_ids: dict[EntityType, set[UUID]],
    late_ids: dict[EntityType, set[UUID]],
) -> str:
    route = f"{request.method} {request.url.path}"
    problems = []
    if unnamed_ids:
        problems.append(f"{route} writes objects that it does not name: {_list(unnamed_ids)}")
    if late_ids:
        problems.append(f"{route} names objects after it writes them: {_list(late_ids)}")
    return "\n".join([*problems, _HOW_TO_FIX])


def _list(object_ids: dict[EntityType, set[UUID]]) -> str:
    return "; ".join(
        f"{entity_type.value} {', '.join(sorted(str(object_id) for object_id in ids))}"
        for entity_type, ids in sorted(object_ids.items())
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
