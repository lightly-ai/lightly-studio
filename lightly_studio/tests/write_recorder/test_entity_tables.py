from __future__ import annotations

import sqlalchemy
from sqlalchemy.orm import class_mapper
from sqlmodel import SQLModel

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.caption import CaptionTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.write_recorder.entity_tables import ENTITY_TABLES
from lightly_studio.write_recorder.entity_type import EntityType

# Tables that point to an annotation or a caption, but do not hold its values.
_NOT_ENTITY_TABLES = {
    # The list has no table for cuboids yet, see `ENTITY_TABLES`.
    "cuboid_3d_annotation",
    # An evaluation run computes these metrics from the annotations. A user does not edit them.
    "evaluation_annotation_metric",
}

# Tables whose primary key is a sample ID, but that do not hold the values of an annotation or a
# caption. They hold the values of other kinds of sample, or link samples.
_NOT_ENTITY_SAMPLE_TABLES = {
    "group",
    "image",
    "mcap",
    "sample_sequence_link",
    "samplegrouplinktable",
    "sequence",
    "video",
    "video_frame",
}


def test_entity_tables__has_each_table_that_points_to_an_object() -> None:
    # A new kind of annotation, for example keypoints, needs a decision: add its table to
    # `ENTITY_TABLES`, or add it to `_NOT_ENTITY_TABLES` with the reason.
    listed_tables = _listed_tables()

    unlisted_table_names = {
        table.name for table in _tables_that_point_to_an_object() if table not in listed_tables
    }

    assert unlisted_table_names == _NOT_ENTITY_TABLES


def test_entity_tables__has_each_entity_type() -> None:
    assert set(ENTITY_TABLES) == set(EntityType)


def test_entity_tables__keyed_by_the_sample_id() -> None:
    for table_classes in ENTITY_TABLES.values():
        for table_class in table_classes:
            primary_key = class_mapper(table_class).primary_key
            assert [column.name for column in primary_key] == ["sample_id"]


def test_entity_tables__base_table_first() -> None:
    assert ENTITY_TABLES[EntityType.ANNOTATION][0] is AnnotationBaseTable
    assert ENTITY_TABLES[EntityType.CAPTION][0] is CaptionTable


def test_entity_tables__has_each_table_keyed_by_a_sample() -> None:
    """Checks the tables that, like `temporal_span`, point to the sample and not to the object.

    Such a table can hold the values of an annotation or a caption, because both are samples. A
    new table keyed by a sample ID needs a decision: add it to `ENTITY_TABLES`, or add it to
    `_NOT_ENTITY_SAMPLE_TABLES`. The test does not find a table whose primary key has more than
    one column, for example one row for each point of an annotation.
    """
    listed_tables = _listed_tables()

    unlisted_table_names = {
        table.name for table in _tables_keyed_by_a_sample() if table not in listed_tables
    }

    assert unlisted_table_names == _NOT_ENTITY_SAMPLE_TABLES


def _listed_tables() -> set[sqlalchemy.sql.FromClause]:
    return {
        class_mapper(table_class).local_table
        for table_classes in ENTITY_TABLES.values()
        for table_class in table_classes
    }


def _tables_keyed_by_a_sample() -> set[sqlalchemy.Table]:
    # The test setup imports all tables, so the metadata has each of them.
    sample_table = class_mapper(SampleTable).local_table
    return {
        table
        for table in SQLModel.metadata.tables.values()
        if len(table.primary_key.columns) == 1
        for foreign_key in table.primary_key.columns[0].foreign_keys
        if foreign_key.column.table is sample_table
    }


def _tables_that_point_to_an_object() -> set[sqlalchemy.Table]:
    # The test setup imports all tables, so the metadata has each of them.
    object_tables = {
        class_mapper(base_table_class).local_table
        for base_table_class, *_ in ENTITY_TABLES.values()
    }
    return {
        table
        for table in SQLModel.metadata.tables.values()
        for foreign_key in table.foreign_keys
        if foreign_key.column.table in object_tables
    }
