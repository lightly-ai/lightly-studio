from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

import pytest
import sqlmodel
from sqlmodel import Session

from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import SampleQueryRequest, SortKey
from tests.helpers_resolvers import create_collection, create_image


class TestDatasetQuery:
    def test_filter_by_sample_ids__filters_samples(self, db_session: Session) -> None:
        dataset = create_collection(session=db_session)
        image1 = create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample1.jpg",
        )
        create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample2.jpg",
        )

        subquery = sqlmodel.select(SampleTable.sample_id).where(
            SampleTable.sample_id == image1.sample_id
        )
        query = DatasetQuery(dataset=dataset, session=db_session)
        result = query.filter_by_sample_ids(subquery).to_list()

        assert len(result) == 1
        assert result[0].sample_id == image1.sample_id

    def test_filter_by_sample_ids__called_twice__raises(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        query = DatasetQuery(dataset=collection, session=db_session)
        subquery = sqlmodel.select(SampleTable.sample_id)

        query.filter_by_sample_ids(subquery)

        with pytest.raises(ValueError, match="filter_by_sample_ids\\(\\) can only be called once"):
            query.filter_by_sample_ids(subquery)

    def test_to_list__default_ordering_by_created_at(self, db_session: Session) -> None:
        """Test that samples are ordered by created_at when no explicit ordering is specified."""
        # Arrange
        dataset = create_collection(session=db_session)

        # Create newer sample first (to ensure db insertion order != created_at order)
        newer_image = create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/newer.jpg",
            width=200,
            height=200,
        )
        # Update created_at to be newer
        newer_image.created_at = datetime(2024, 1, 2, 14, 0, 0, tzinfo=timezone.utc)
        db_session.add(newer_image)
        db_session.commit()
        db_session.refresh(newer_image)

        # Create older sample second
        older_image = create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/older.jpg",
            width=100,
            height=100,
        )
        # Update created_at to be older
        older_image.created_at = datetime(2023, 12, 31, 10, 0, 0, tzinfo=timezone.utc)
        db_session.add(older_image)
        db_session.commit()
        db_session.refresh(older_image)

        # Act - execute query without any explicit ordering
        query = DatasetQuery(dataset=dataset, session=db_session)
        result_samples = query.to_list()

        # Assert - samples should be ordered by created_at in ascending order
        assert len(result_samples) == 2
        assert result_samples[0].created_at < result_samples[1].created_at
        assert result_samples[0].sample_id == older_image.sample_id
        assert result_samples[1].sample_id == newer_image.sample_id

    def test_to_list__all_operations_combined(self, db_session: Session) -> None:
        """Test all operations combined."""
        # Arrange
        dataset = create_collection(session=db_session)
        create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/zebra.jpg",
            width=100,
            height=100,
        )
        create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/alpha.jpg",
            width=150,
            height=150,
        )
        create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/beta.jpg",
            width=300,  # This will be filtered out
            height=300,
        )

        # Act
        query = DatasetQuery(dataset=dataset, session=db_session)
        result_samples = (
            query.match(ImageSampleField.width < 200)
            .order_by(OrderByField(ImageSampleField.file_name).desc())
            .slice(offset=0, limit=3)
            .to_list()
        )

        # Assert
        assert len(result_samples) == 2
        # Should be ordered reverse alphabetically: zebra.jpg, alpha.jpg
        assert result_samples[0].file_name == "zebra.jpg"
        assert result_samples[1].file_name == "alpha.jpg"

    def test_iter(self, db_session: Session) -> None:
        """Test that iterating over DatasetQuery yields samples correctly."""
        # Arrange
        dataset = create_collection(session=db_session)
        image1 = create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample1.png",
        )
        image2 = create_image(
            session=db_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/sample2.png",
        )

        # Act
        query = DatasetQuery(dataset=dataset, session=db_session)

        # Assert
        it = iter(query)
        assert next(it).sample_id == image1.sample_id
        assert next(it).sample_id == image2.sample_id
        with pytest.raises(StopIteration):
            next(it)

    def test_export_request(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        query = DatasetQuery(dataset=collection, session=db_session)
        query.match(ImageSampleField.width > 10).order_by(OrderByField(ImageSampleField.width))
        query.slice(offset=2, limit=10)

        assert query._export_request() == SampleQueryRequest(
            query_expr=QueryExpr(
                match_expr=IntegerExpr(
                    field=FieldRef(table="image", name="width"),
                    operator=OrdinalComparisonOperator.GT,
                    value=10,
                )
            ),
            sort=[SortKey(field=FieldRef(table="image", name="width"))],
            offset=2,
        )
        assert query.slice_limit == 10

    @pytest.mark.parametrize(
        "restrict",
        [
            lambda query: query.filter_by_sample_ids(sqlmodel.select(SampleTable.sample_id)),
        ],
    )
    def test_export_request__sample_ids(
        self, db_session: Session, restrict: Callable[[DatasetQuery], DatasetQuery]
    ) -> None:
        collection = create_collection(session=db_session)
        query = restrict(DatasetQuery(dataset=collection, session=db_session))

        assert query._export_request() is None

    def test_evaluation_request__ordered(self, db_session: Session) -> None:
        collection = create_collection(session=db_session)
        query = DatasetQuery(dataset=collection, session=db_session)
        query.match(ImageSampleField.width > 10).order_by(OrderByField(ImageSampleField.width))

        assert query._evaluation_request() == SampleQueryRequest(
            query_expr=QueryExpr(
                match_expr=IntegerExpr(
                    field=FieldRef(table="image", name="width"),
                    operator=OrdinalComparisonOperator.GT,
                    value=10,
                )
            )
        )

    @pytest.mark.parametrize(
        "restrict",
        [
            lambda query: query.slice(limit=10),
            lambda query: query.filter_by_sample_ids(sqlmodel.select(SampleTable.sample_id)),
        ],
    )
    def test_evaluation_request__slice_or_sample_ids(
        self, db_session: Session, restrict: Callable[[DatasetQuery], DatasetQuery]
    ) -> None:
        collection = create_collection(session=db_session)
        query = restrict(DatasetQuery(dataset=collection, session=db_session))

        assert query._evaluation_request() is None
