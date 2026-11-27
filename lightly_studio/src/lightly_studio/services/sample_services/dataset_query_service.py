"""Get the samples of a dataset query with SQL."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TypeVar
from uuid import UUID

from sqlalchemy import orm
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.order_by import OrderByExpression, OrderByField
from lightly_studio.models.image import ImageTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.video import VideoTable

_Table = TypeVar("_Table", ImageTable, VideoTable)


@dataclass(frozen=True)
class SqlSampleQuery:
    """The filter, the order and the slice of the samples of a collection.

    Attributes:
        match_expression: The filter. None gets all samples.
        order_by: The order. Empty uses the default order. The sample ID breaks ties.
        sample_ids: A subquery of the sample IDs to get. None gets all samples.
        offset: The number of samples to skip.
        limit: The maximum number of samples. None gets all samples.
    """

    match_expression: MatchExpression | None = None
    order_by: Sequence[OrderByExpression] = ()
    sample_ids: SelectOfScalar[UUID] | None = None
    offset: int = 0
    limit: int | None = None


def get_images(session: Session, collection_id: UUID, query: SqlSampleQuery) -> list[ImageTable]:
    """Get the images of a collection that match a query. The default order is by creation."""
    order_by = query.order_by or [OrderByField(ImageSampleField.created_at)]
    statement = _select(table=ImageTable, collection_id=collection_id)
    return _get(session=session, statement=statement, query=replace(query, order_by=order_by))


def get_videos(session: Session, collection_id: UUID, query: SqlSampleQuery) -> list[VideoTable]:
    """Get the videos of a collection that match a query. Without an order, any order is used."""
    statement = _select(table=VideoTable, collection_id=collection_id)
    return _get(session=session, statement=statement, query=query)


def _select(table: type[_Table], collection_id: UUID) -> SelectOfScalar[_Table]:
    # Join the base sample so the sample wrappers need no query per sample.
    return (
        select(table)
        .join(table.sample)
        .options(orm.contains_eager(table.sample))
        .where(SampleTable.collection_id == collection_id)
    )


def _get(
    session: Session, statement: SelectOfScalar[_Table], query: SqlSampleQuery
) -> list[_Table]:
    if query.match_expression is not None:
        statement = statement.where(query.match_expression.get())
    if query.sample_ids is not None:
        statement = statement.where(col(SampleTable.sample_id).in_(query.sample_ids))
    for expression in query.order_by:
        statement = expression.apply(statement)
    if query.order_by:
        # The sample ID breaks ties, as in the transport.
        statement = statement.order_by(col(SampleTable.sample_id))
    return list(session.exec(statement.offset(query.offset).limit(query.limit)))
