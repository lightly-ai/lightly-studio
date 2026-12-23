"""Reads the annotations and captions of a database, so that two states can be compared."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import sqlalchemy
from sqlalchemy.orm import class_mapper
from sqlmodel import Session, SQLModel

from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.utils import batching
from lightly_studio.write_recorder.entity_tables import ENTITY_TABLES
from lightly_studio.write_recorder.entity_type import EntityType

# Splits a query into queries that read only some objects, by the column of the object ID.
_Narrow = Callable[[sqlalchemy.Select[Any], sqlalchemy.Column[Any]], list[sqlalchemy.Select[Any]]]


@dataclass(frozen=True)
class Snapshot:
    """The annotations and captions in the database at one time.

    Attributes:
        rows: The values of each row, by table name and the ID of the annotation or caption.
        entity_types: The type of each annotation and caption. Interpolated cuboids are not in
            it.
    """

    rows: dict[tuple[str, UUID], tuple[Any, ...]]
    entity_types: dict[UUID, EntityType]

    def only(self, object_ids: Collection[UUID]) -> Snapshot:
        """Returns the part of the snapshot that has the given objects."""
        return Snapshot(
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

    def replace(self, object_ids: Collection[UUID], current: Snapshot) -> Snapshot:
        """Returns the snapshot with the given objects in their state in `current`."""
        others = self.only(object_ids={row_key[1] for row_key in self.rows} - set(object_ids))
        replaced = current.only(object_ids=object_ids)
        return Snapshot(
            rows={**others.rows, **replaced.rows},
            entity_types={**others.entity_types, **replaced.entity_types},
        )


def read_all(session: Session) -> Snapshot:
    """Reads all annotations and captions that the session sees."""
    return _read(session=session, narrow=lambda query, _: [query])


def read_objects(session: Session, object_ids: Collection[UUID]) -> Snapshot:
    """Reads the given objects, with the writes that the session did not commit yet."""
    # The queries do not flush the changed objects of the session on their own.
    session.flush()
    batches = list(batching.batched(items=object_ids))
    return _read(
        session=session,
        narrow=lambda query, id_column: [query.where(id_column.in_(batch)) for batch in batches],
    )


def find_changed_ids(before: Snapshot, after: Snapshot) -> dict[EntityType, set[UUID]]:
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


def _read(session: Session, narrow: _Narrow) -> Snapshot:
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
    return Snapshot(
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
