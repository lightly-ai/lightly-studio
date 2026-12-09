"""Database integration tests for query_translation.

Each test builds a query expression model, translates it via
``query_translation.to_match_expression``, and executes it against a populated
database through ``DatasetQuery.match``.  One representative operator per field
type keeps the suite focused while still covering the full translation pipeline.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlmodel import Session

from lightly_studio.core.dataset_query import query_translation
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.query_expr import (
    AndExpr,
    ClassificationMatchExpr,
    DatetimeExpr,
    EqualityComparisonOperator,
    FieldRef,
    IntegerExpr,
    NotExpr,
    ObjectDetectionMatchExpr,
    OrdinalComparisonOperator,
    OrdinalFloatExpr,
    OrExpr,
    QueryExpr,
    SegmentationMaskMatchExpr,
    StringExpr,
    TagsContainsExpr,
)
from lightly_studio.resolvers import tag_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
    create_tag,
)

pytestmark = pytest.mark.usefixtures("both_transports")


def test_to_match_expression__string_eq(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    target = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/target.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/other.jpg")

    expr = StringExpr(
        field=FieldRef(table="image", name="file_name"),
        operator=EqualityComparisonOperator.EQ,
        value="target.jpg",
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [target.sample_id]


def test_to_match_expression__integer_gt(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/small.jpg", width=100
    )
    big = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/big.jpg", width=800
    )

    expr = IntegerExpr(
        field=FieldRef(table="image", name="width"),
        operator=OrdinalComparisonOperator.GT,
        value=500,
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [big.sample_id]


def test_to_match_expression__datetime_gt(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    cutoff = datetime(2024, 6, 1, tzinfo=timezone.utc)

    old = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/old.jpg"
    )
    old.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    persistent_session.add(old)

    new = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/new.jpg"
    )
    new.created_at = datetime(2024, 12, 1, tzinfo=timezone.utc)
    persistent_session.add(new)
    persistent_session.commit()

    expr = DatetimeExpr(
        field=FieldRef(table="image", name="created_at"),
        operator=OrdinalComparisonOperator.GT,
        value=cutoff,
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [new.sample_id]


def test_to_match_expression__tags_contains(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg")

    tag = create_tag(session=persistent_session, collection_id=cid, tag_name="reviewed")
    tag_resolver.add_tag_to_sample(
        session=persistent_session, tag_id=tag.tag_id, sample=image1.sample
    )

    expr = TagsContainsExpr(
        field=FieldRef(table="image", name="tags"),
        tag_name="reviewed",
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__classification_match(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/cat.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/dog.jpg")

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="cat"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
    )

    expr = ClassificationMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="classification", name="class_name"),
            operator=EqualityComparisonOperator.EQ,
            value="cat",
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__classification_source(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/cat.jpg"
    )
    image2 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/dog.jpg"
    )

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="cat"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="ground_truth",
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image2.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="predictions",
    )

    expr = ClassificationMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="classification", name="source"),
            operator=EqualityComparisonOperator.EQ,
            value="ground_truth",
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__classification_confidence(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/cat.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/dog.jpg")

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="cat"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"confidence": 0.8},
    )

    expr = ClassificationMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="classification", name="confidence"),
            operator=OrdinalComparisonOperator.GTE,
            value=0.7,
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__classification_confidence_no_match(
    persistent_session: Session,
) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/cat.jpg"
    )

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="cat"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_data={"confidence": 0.8},
    )

    expr = ClassificationMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="classification", name="confidence"),
            operator=OrdinalComparisonOperator.LT,
            value=0.7,
        )
    )

    results = (
        DatasetQuery(dataset=dataset).match(query_translation.to_match_expression(expr)).to_list()
    )

    assert results == []


def test_to_match_expression__classification_confidence_none_no_match(
    persistent_session: Session,
) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/cat.jpg"
    )

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="cat"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
    )

    expr = ClassificationMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="classification", name="confidence"),
            operator=OrdinalComparisonOperator.GTE,
            value=0.7,
        )
    )

    results = (
        DatasetQuery(dataset=dataset).match(query_translation.to_match_expression(expr)).to_list()
    )

    assert results == []


def test_to_match_expression__object_detection_match(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    image2 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg"
    )

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_data={"x": 0, "y": 0, "width": 100, "height": 100},
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image2.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_data={"x": 0, "y": 0, "width": 10, "height": 10},
    )

    expr = ObjectDetectionMatchExpr(
        subexpr=IntegerExpr(
            field=FieldRef(table="object_detection", name="width"),
            operator=OrdinalComparisonOperator.GT,
            value=50,
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__object_detection_source(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg")

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_collection_name="predictions",
        annotation_data={"x": 0, "y": 0, "width": 100, "height": 100},
    )

    expr = ObjectDetectionMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="object_detection", name="source"),
            operator=EqualityComparisonOperator.EQ,
            value="predictions",
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__object_detection_confidence(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg")

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_data={"x": 0, "y": 0, "width": 100, "height": 100, "confidence": 0.95},
    )

    expr = ObjectDetectionMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="object_detection", name="confidence"),
            operator=OrdinalComparisonOperator.GT,
            value=0.9,
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__object_detection_confidence_no_match(
    persistent_session: Session,
) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.OBJECT_DETECTION,
        annotation_data={"x": 0, "y": 0, "width": 100, "height": 100, "confidence": 0.95},
    )

    expr = ObjectDetectionMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="object_detection", name="confidence"),
            operator=OrdinalComparisonOperator.GT,
            value=0.99,
        )
    )

    results = (
        DatasetQuery(dataset=dataset).match(query_translation.to_match_expression(expr)).to_list()
    )

    assert results == []


def test_to_match_expression__segmentation_mask_match(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg")

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
    )

    expr = SegmentationMaskMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="segmentation_mask", name="class_name"),
            operator=EqualityComparisonOperator.EQ,
            value="person",
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__segmentation_mask_source(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg")

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_collection_name="ground_truth",
    )

    expr = SegmentationMaskMatchExpr(
        subexpr=StringExpr(
            field=FieldRef(table="segmentation_mask", name="source"),
            operator=EqualityComparisonOperator.EQ,
            value="ground_truth",
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__segmentation_mask_confidence(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg")

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_data={"confidence": 0.4},
    )

    expr = SegmentationMaskMatchExpr(
        subexpr=OrdinalFloatExpr(
            field=FieldRef(table="segmentation_mask", name="confidence"),
            operator=OrdinalComparisonOperator.LTE,
            value=0.5,
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image1.sample_id]


def test_to_match_expression__and(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    create_image(
        session=persistent_session,
        collection_id=cid,
        file_path_abs="/path/to/small_short.jpg",
        width=100,
        height=100,
    )
    target = create_image(
        session=persistent_session,
        collection_id=cid,
        file_path_abs="/path/to/big_tall.jpg",
        width=800,
        height=600,
    )
    create_image(
        session=persistent_session,
        collection_id=cid,
        file_path_abs="/path/to/big_short.jpg",
        width=800,
        height=100,
    )

    expr = AndExpr(
        children=[
            IntegerExpr(
                field=FieldRef(table="image", name="width"),
                operator=OrdinalComparisonOperator.GT,
                value=500,
            ),
            IntegerExpr(
                field=FieldRef(table="image", name="height"),
                operator=OrdinalComparisonOperator.GT,
                value=500,
            ),
        ]
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [target.sample_id]


def test_to_match_expression__or(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    img_a = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/a.jpg"
    )
    img_b = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/b.jpg"
    )
    create_image(session=persistent_session, collection_id=cid, file_path_abs="/path/to/c.jpg")

    expr = OrExpr(
        children=[
            StringExpr(
                field=FieldRef(table="image", name="file_name"),
                operator=EqualityComparisonOperator.EQ,
                value="a.jpg",
            ),
            StringExpr(
                field=FieldRef(table="image", name="file_name"),
                operator=EqualityComparisonOperator.EQ,
                value="b.jpg",
            ),
        ]
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert {r.sample_id for r in results} == {img_a.sample_id, img_b.sample_id}


def test_to_match_expression__not(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    create_image(
        session=persistent_session,
        collection_id=cid,
        file_path_abs="/path/to/small.jpg",
        width=100,
    )
    big = create_image(
        session=persistent_session,
        collection_id=cid,
        file_path_abs="/path/to/big.jpg",
        width=800,
    )

    expr = NotExpr(
        child=IntegerExpr(
            field=FieldRef(table="image", name="width"),
            operator=OrdinalComparisonOperator.LT,
            value=500,
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [big.sample_id]


def test_to_match_expression__polygon_match_expr(persistent_session: Session) -> None:
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    image1 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/1.jpg"
    )
    image2 = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/2.jpg"
    )

    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="person"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image1.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(5.0, 0.0), (15.0, 0.0), (15.0, 10.0)]],
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=image2.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        polygons=[[(80.0, 0.0), (90.0, 0.0), (90.0, 10.0)]],
    )

    query_expr = QueryExpr.model_validate(
        {
            "match_expr": {
                "type": "polygon_match_expr",
                "subexpr": {
                    "type": "integer_expr",
                    "field": {"table": "polygon", "name": "x"},
                    "operator": ">",
                    "value": 50,
                },
            }
        }
    )
    match = query_translation.to_match_expression(query_expr.match_expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    assert [r.sample_id for r in results] == [image2.sample_id]
