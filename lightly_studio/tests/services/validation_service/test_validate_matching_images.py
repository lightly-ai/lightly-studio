from __future__ import annotations

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.services import validation_service
from tests.api.routes.api.evaluation import helpers as evaluation_helpers
from tests.helpers_resolvers import create_collection

# Each box spans x from 50 to 70, so it is out of bounds only in the image of width 60. It spans
# y from 0 to 10, inside the image height of 1080 that the helper sets.
IMAGE_WIDTHS = (60, 100)
ANNOTATION_BOX = {"x": 50, "y": 0, "width": 20, "height": 10}


@pytest.mark.parametrize(
    ("sample_query", "limit", "out_of_bounds_count"),
    [
        (SampleQueryRequest(), None, 1),
        (
            SampleQueryRequest(
                query_expr=QueryExpr(
                    match_expr=IntegerExpr(
                        field=FieldRef(table="image", name="width"),
                        operator=OrdinalComparisonOperator.GT,
                        value=80,
                    )
                )
            ),
            None,
            0,
        ),
        (SampleQueryRequest(offset=1), None, 0),
        (SampleQueryRequest(), 0, 0),
    ],
)
def test_validate_matching_images(
    db_session: Session,
    sample_query: SampleQueryRequest,
    limit: int | None,
    out_of_bounds_count: int,
) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(
        db_session=db_session,
        image_widths=IMAGE_WIDTHS,
        annotation_data=ANNOTATION_BOX,
    )

    report = validation_service.validate_matching_images(
        session=db_session,
        collection_id=collection.collection_id,
        request=sample_query,
        limit=limit,
        annotation_source="pred",
    )

    assert report.degenerate_boxes == []
    assert len(report.out_of_bounds_boxes) == out_of_bounds_count


def test_validate_matching_images__unknown_annotation_source(db_session: Session) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(db_session=db_session)

    with pytest.raises(ValueError, match=r"^Annotation source 'unknown' not found\.$"):
        validation_service.validate_matching_images(
            session=db_session,
            collection_id=collection.collection_id,
            request=SampleQueryRequest(),
            limit=None,
            annotation_source="unknown",
        )


def test_validate_matching_images__unknown_collection(db_session: Session) -> None:
    with pytest.raises(ValueError, match=r"is not an image collection"):
        validation_service.validate_matching_images(
            session=db_session,
            collection_id=uuid4(),
            request=SampleQueryRequest(),
            limit=None,
            annotation_source="pred",
        )


def test_validate_matching_images__video_collection(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id

    with pytest.raises(ValueError, match=r"is not an image collection"):
        validation_service.validate_matching_images(
            session=db_session,
            collection_id=collection_id,
            request=SampleQueryRequest(),
            limit=None,
            annotation_source="pred",
        )
