"""Tests for translating query expression models into dataset-query expressions."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from lightly_studio.core.dataset_query import query_translation
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.metadata_expression import MetadataComparisonExpression
from lightly_studio.errors import QueryExprError
from lightly_studio.models.query_expr import (
    AndExpr,
    ClassificationMatchExpr,
    DatetimeExpr,
    EqualityComparisonOperator,
    EqualityFloatExpr,
    FieldRef,
    IntegerExpr,
    MetadataComparisonExpr,
    NotExpr,
    ObjectDetectionMatchExpr,
    OrdinalComparisonOperator,
    OrdinalFloatExpr,
    OrExpr,
    QueryExpr,
    SegmentationMaskMatchExpr,
    StringExpr,
    TagsContainsExpr,
    VideoEventMatchExpr,
)


@pytest.mark.parametrize("operator", list(OrdinalComparisonOperator))
@pytest.mark.parametrize("value", [1, 0.8])
def test_to_match_expression__metadata_numbers(
    operator: OrdinalComparisonOperator, value: int | float
) -> None:
    expr = MetadataComparisonExpr(path="odometry.acc[1]", operator=operator, value=value)
    translated = query_translation.to_match_expression(expr=expr)
    assert isinstance(translated, MetadataComparisonExpression)
    assert translated.path == "odometry.acc[1]"
    assert translated.comparison == operator.value
    assert translated.value == value


def test_to_match_expression__event_without_video_scope() -> None:
    expr = VideoEventMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="event", name="class_name"),
            operator=EqualityComparisonOperator.EQ,
            value="run",
        )
    )
    with pytest.raises(QueryExprError):
        query_translation.to_match_expression(expr=expr)


def test_to_match_expression__string_eq() -> None:
    expr = StringExpr(
        field=FieldRef(table="image", name="file_name"),
        operator=EqualityComparisonOperator.EQ,
        value="cat.jpg",
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "image.file_name = 'cat.jpg'" in sql


def test_to_match_expression__string_neq() -> None:
    expr = StringExpr(
        field=FieldRef(table="image", name="file_name"),
        operator=EqualityComparisonOperator.NEQ,
        value="dog.jpg",
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "image.file_name != 'dog.jpg'" in sql


def test_to_match_expression__string_unknown_field() -> None:
    expr = StringExpr(
        field=FieldRef(table="image", name="nonexistent"),
        operator=EqualityComparisonOperator.EQ,
        value="x",
    )
    with pytest.raises(QueryExprError, match="Unknown string field"):
        query_translation.to_match_expression(expr)


@pytest.mark.parametrize(
    ("operator", "expected_op"),
    [
        (OrdinalComparisonOperator.LT, "<"),
        (OrdinalComparisonOperator.LTE, "<="),
        (OrdinalComparisonOperator.GT, ">"),
        (OrdinalComparisonOperator.GTE, ">="),
        (OrdinalComparisonOperator.EQ, "="),
        (OrdinalComparisonOperator.NEQ, "!="),
    ],
)
def test_to_match_expression__integer_operators(
    operator: OrdinalComparisonOperator, expected_op: str
) -> None:
    expr = IntegerExpr(
        field=FieldRef(table="image", name="width"),
        operator=operator,
        value=800,
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert f"image.width {expected_op} 800" in sql


def test_to_match_expression__integer_unknown_field() -> None:
    expr = IntegerExpr(
        field=FieldRef(table="image", name="depth"),
        operator=OrdinalComparisonOperator.EQ,
        value=3,
    )
    with pytest.raises(QueryExprError, match="Unknown integer field"):
        query_translation.to_match_expression(expr)


def test_to_match_expression__integer_wrong_type_for_valid_field() -> None:
    expr = ClassificationMatchExpr(
        subexpr=IntegerExpr(
            field=FieldRef(table="classification", name="class_name"),
            operator=OrdinalComparisonOperator.EQ,
            value=3,
        )
    )
    with pytest.raises(QueryExprError, match="Unknown integer field"):
        query_translation.to_match_expression(expr)


def test_to_match_expression__datetime_gt() -> None:
    dt = datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    expr = DatetimeExpr(
        field=FieldRef(table="image", name="created_at"),
        operator=OrdinalComparisonOperator.GT,
        value=dt,
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "image.created_at >" in sql
    assert "2024-01-15" in sql


def test_to_match_expression__datetime_unknown_field() -> None:
    expr = DatetimeExpr(
        field=FieldRef(table="image", name="updated_at"),
        operator=OrdinalComparisonOperator.EQ,
        value=datetime(2024, 1, 1, tzinfo=timezone.utc),
    )
    with pytest.raises(QueryExprError, match="Unknown datetime field"):
        query_translation.to_match_expression(expr)


def test_to_match_expression__ordinal_float_lt() -> None:
    expr = OrdinalFloatExpr(
        field=FieldRef(table="video", name="fps"),
        operator=OrdinalComparisonOperator.LT,
        value=30.0,
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "video.fps < cast(30.0 as float)" in sql


def test_to_match_expression__ordinal_float_unknown_field() -> None:
    expr = OrdinalFloatExpr(
        field=FieldRef(table="video", name="bitrate"),
        operator=OrdinalComparisonOperator.EQ,
        value=1.0,
    )
    with pytest.raises(QueryExprError, match="Unknown ordinal float field"):
        query_translation.to_match_expression(expr)


def test_to_match_expression__equality_float_eq() -> None:
    expr = EqualityFloatExpr(
        field=FieldRef(table="video", name="duration_s"),
        operator=EqualityComparisonOperator.EQ,
        value=10.5,
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "video.duration_s = cast(10.5 as float)" in sql


def test_to_match_expression__equality_float_neq() -> None:
    expr = EqualityFloatExpr(
        field=FieldRef(table="video", name="duration_s"),
        operator=EqualityComparisonOperator.NEQ,
        value=0,
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "video.duration_s != 0" in sql


def test_to_match_expression__equality_float_unknown_field() -> None:
    expr = EqualityFloatExpr(
        field=FieldRef(table="image", name="size_mb"),
        operator=EqualityComparisonOperator.EQ,
        value=1.0,
    )
    with pytest.raises(QueryExprError, match="Unknown equality float field"):
        query_translation.to_match_expression(expr)


def test_to_match_expression__tags_contains() -> None:
    expr = TagsContainsExpr(
        field=FieldRef(table="image", name="tags"),
        tag_name="reviewed",
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "exists" in sql
    assert "tag.name = 'reviewed'" in sql


def test_to_match_expression__tags_unknown_field() -> None:
    expr = TagsContainsExpr(
        field=FieldRef(table="image", name="labels"),
        tag_name="x",
    )
    with pytest.raises(QueryExprError, match="Unknown tags field"):
        query_translation.to_match_expression(expr)


@pytest.mark.parametrize(
    "annotation_type", ["classification", "object_detection", "segmentation_mask"]
)
@pytest.mark.parametrize("criteria", [{}, {"subexpr": None}], ids=["omitted", "null"])
def test_to_match_expression__any_annotation_of_type(
    annotation_type: str, criteria: dict[str, None]
) -> None:
    query = QueryExpr.model_validate(
        {"match_expr": {"type": f"{annotation_type}_match_expr", **criteria}}
    )
    sql = _to_sql(query_translation.to_match_expression(expr=query.match_expr))
    assert "exists" in sql
    assert f"annotation_type = '{annotation_type}'" in sql


def test_to_match_expression__classification_match() -> None:
    subexpr = StringExpr(
        field=FieldRef(table="classification", name="class_name"),
        operator=EqualityComparisonOperator.EQ,
        value="cat",
    )
    expr = ClassificationMatchExpr(subexpr=subexpr)
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "exists" in sql
    assert "annotation_type = 'classification'" in sql
    assert "annotation_label_name = 'cat'" in sql


def test_to_match_expression__classification_source() -> None:
    expr = ClassificationMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="classification", name="source"),
            operator=EqualityComparisonOperator.EQ,
            value="ground_truth",
        )
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "collection.name = 'ground_truth'" in sql


def test_to_match_expression__classification_confidence() -> None:
    expr = ClassificationMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="classification", name="confidence"),
            operator=OrdinalComparisonOperator.GTE,
            value=0.7,
        )
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "annotation_base.confidence >= cast(0.7 as float)" in sql


def test_to_match_expression__object_detection_match() -> None:
    subexpr = IntegerExpr(
        field=FieldRef(table="object_detection", name="width"),
        operator=OrdinalComparisonOperator.GT,
        value=50,
    )
    expr = ObjectDetectionMatchExpr(subexpr=subexpr)
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "exists" in sql
    assert "annotation_type = 'object_detection'" in sql
    assert "object_detection_annotation.width > 50" in sql


def test_to_match_expression__object_detection_source() -> None:
    expr = ObjectDetectionMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="object_detection", name="source"),
            operator=EqualityComparisonOperator.EQ,
            value="predictions",
        )
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "collection.name = 'predictions'" in sql


def test_to_match_expression__object_detection_confidence() -> None:
    expr = ObjectDetectionMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="object_detection", name="confidence"),
            operator=OrdinalComparisonOperator.GT,
            value=0.9,
        )
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "annotation_base.confidence > cast(0.9 as float)" in sql


def test_to_match_expression__segmentation_mask_match() -> None:
    subexpr = StringExpr(
        field=FieldRef(table="segmentation_mask", name="class_name"),
        operator=EqualityComparisonOperator.EQ,
        value="person",
    )
    expr = SegmentationMaskMatchExpr(subexpr=subexpr)
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "exists" in sql
    assert "annotation_type = 'segmentation_mask'" in sql
    assert "annotation_label_name = 'person'" in sql


def test_to_match_expression__segmentation_mask_source() -> None:
    expr = SegmentationMaskMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="segmentation_mask", name="source"),
            operator=EqualityComparisonOperator.EQ,
            value="ground_truth",
        )
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "collection.name = 'ground_truth'" in sql


def test_to_match_expression__segmentation_mask_confidence() -> None:
    expr = SegmentationMaskMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="segmentation_mask", name="confidence"),
            operator=OrdinalComparisonOperator.LTE,
            value=0.5,
        )
    )
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "annotation_base.confidence <= cast(0.5 as float)" in sql


def test_to_match_expression__and() -> None:
    child_a = IntegerExpr(
        field=FieldRef(table="image", name="width"),
        operator=OrdinalComparisonOperator.GT,
        value=100,
    )
    child_b = IntegerExpr(
        field=FieldRef(table="image", name="height"),
        operator=OrdinalComparisonOperator.LT,
        value=500,
    )
    expr = AndExpr(children=[child_a, child_b])
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "image.width > 100" in sql
    assert "image.height < 500" in sql
    assert " and " in sql


def test_to_match_expression__or() -> None:
    child_a = StringExpr(
        field=FieldRef(table="image", name="file_name"),
        operator=EqualityComparisonOperator.EQ,
        value="a.jpg",
    )
    child_b = StringExpr(
        field=FieldRef(table="image", name="file_name"),
        operator=EqualityComparisonOperator.EQ,
        value="b.jpg",
    )
    expr = OrExpr(children=[child_a, child_b])
    sql = _to_sql(query_translation.to_match_expression(expr))
    assert "file_name = 'a.jpg'" in sql
    assert "file_name = 'b.jpg'" in sql
    assert " or " in sql


def test_to_match_expression__not() -> None:
    child = IntegerExpr(
        field=FieldRef(table="image", name="width"),
        operator=OrdinalComparisonOperator.LT,
        value=100,
    )
    expr = NotExpr(child=child)
    sql = _to_sql(query_translation.to_match_expression(expr))
    # NOT(width < 100) is compiled as width >= 100 by SQLAlchemy.
    assert "image.width >= 100" in sql


def test_to_match_expression__nested_and_or() -> None:
    """AND containing an OR should produce correct SQL."""
    or_expr = OrExpr(
        children=[
            IntegerExpr(
                field=FieldRef(table="image", name="width"),
                operator=OrdinalComparisonOperator.EQ,
                value=100,
            ),
            IntegerExpr(
                field=FieldRef(table="image", name="width"),
                operator=OrdinalComparisonOperator.EQ,
                value=200,
            ),
        ]
    )
    and_expr = AndExpr(
        children=[
            IntegerExpr(
                field=FieldRef(table="image", name="height"),
                operator=OrdinalComparisonOperator.GT,
                value=50,
            ),
            or_expr,
        ]
    )
    sql = _to_sql(query_translation.to_match_expression(and_expr))
    assert "image.height > 50" in sql
    assert "image.width = 100" in sql
    assert "image.width = 200" in sql
    assert " and " in sql
    assert " or " in sql


def _to_sql(expr: MatchExpression) -> str:
    """Compile a MatchExpression to a lowercase SQL string for assertions."""
    return str(expr.get().compile(compile_kwargs={"literal_binds": True})).lower()
