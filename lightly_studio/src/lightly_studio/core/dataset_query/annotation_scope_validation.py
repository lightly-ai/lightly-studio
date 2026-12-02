"""Validate that annotation criteria are inside an annotation query."""

# TODO(Michal, 11/2026): Remove this module when dataset queries no longer use the SQL path.
# Then query_translation checks the annotation scope of each query.

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import InstrumentedAttribute

from lightly_studio.core.dataset_query.annotation_expression import (
    AnnotationSourceMatchExpression,
    RelationshipMatchExpression,
)
from lightly_studio.core.dataset_query.boolean_expression import AND, NOT, OR
from lightly_studio.core.dataset_query.field_expression import (
    ComparableFieldExpression,
    OrdinalFieldExpression,
)
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.sample_evaluation_query import SampleEvaluationQuery
from lightly_studio.core.dataset_query.video_frame_query import VideoFrameQuery
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable


def validate(match_expression: MatchExpression) -> None:
    """Check that each annotation criterion is inside an annotation query.

    Outside its annotation query, an annotation criterion matches the annotations of all samples.

    Raises:
        ValueError: If an annotation criterion is outside an annotation query.
    """
    if isinstance(match_expression, (AND, OR)):
        for term in match_expression.terms:
            validate(match_expression=term)
    elif isinstance(match_expression, NOT):
        validate(match_expression=match_expression.term)
    elif isinstance(match_expression, VideoFrameQuery):
        validate(match_expression=match_expression.criterion)
    elif isinstance(match_expression, SampleEvaluationQuery):
        for criterion in match_expression.criteria:
            validate(match_expression=criterion)
    # TODO(Michal, 12/2026): Reject a field of another annotation type inside an annotation
    # query, for example PolygonQuery(ObjectDetectionField.width > 20).
    elif _is_annotation_criterion(match_expression=match_expression):
        raise ValueError(
            "An annotation field requires its annotation query, "
            "for example PolygonQuery(PolygonField.width > 20)."
        )


def _is_annotation_criterion(match_expression: MatchExpression) -> bool:
    if isinstance(match_expression, AnnotationSourceMatchExpression):
        return True
    if isinstance(match_expression, RelationshipMatchExpression):
        return _is_annotation_attribute(attribute=match_expression.relationship)
    if isinstance(match_expression, (OrdinalFieldExpression, ComparableFieldExpression)):
        return _is_annotation_attribute(attribute=match_expression.field.get_sqlmodel_field())
    return False


def _is_annotation_attribute(attribute: Any) -> bool:
    return isinstance(attribute, InstrumentedAttribute) and attribute.class_ is AnnotationBaseTable
