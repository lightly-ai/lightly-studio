"""Database tests for illegal cross-context query expressions.

These queries are valid at the Pydantic model level (they parse without error)
but are semantically wrong — for example, using an image field inside a
classification matcher.  The tests document the current behaviour so regressions or
future validation improvements are caught.

Illegal queries should be rejected at the user interaction layer (e.g. in the frontend
GUI composer).
"""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.core.dataset_query import query_translation
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.query_expr import (
    ClassificationMatchExpr,
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
)
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_to_match_expression__image_field_inside_classification_matcher(
    persistent_session: Session,
) -> None:
    """image.width inside ClassificationMatchExpr is nonsensical.

    The generated SQL nests ``image.width > 500`` inside
    ``EXISTS (SELECT 1 FROM annotation_base WHERE ...)``.  Because the DB
    engine resolves image.width from the outer query scope, the condition
    evaluates on the image row rather than the annotation — silently producing
    wrong results.
    """
    dataset = create_collection(session=persistent_session)
    cid = dataset.collection_id
    wide_image = create_image(
        session=persistent_session, collection_id=cid, file_path_abs="/path/to/wide.jpg", width=800
    )
    narrow_image = create_image(
        session=persistent_session,
        collection_id=cid,
        file_path_abs="/path/to/narrow.jpg",
        width=200,
    )
    label = create_annotation_label(
        session=persistent_session, root_collection_id=cid, label_name="cat"
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=wide_image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
    )
    create_annotation(
        session=persistent_session,
        collection_id=cid,
        sample_id=narrow_image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
    )

    expr = ClassificationMatchExpr(
        subexpr=IntegerExpr(
            field=FieldRef(table="image", name="width"),
            operator=OrdinalComparisonOperator.GT,
            value=500,
        )
    )
    match = query_translation.to_match_expression(expr)
    results = DatasetQuery(dataset=dataset).match(match).to_list()

    # Wrong: both samples have the same classification annotation shape, but
    # only the wide image matches because image.width is resolved from the
    # outer image row inside the classification subquery.
    assert [result.sample_id for result in results] == [wide_image.sample_id]
