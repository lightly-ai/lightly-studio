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
from lightly_studio.core.dataset_query.video_sample_field import VideoSampleField
from lightly_studio.models.collection import SampleType
from lightly_studio.models.group import GroupTable
from lightly_studio.models.image import ImageTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.video import VideoFrameTable, VideoTable

_SampleTable = ImageTable | VideoTable | GroupTable | VideoFrameTable
_Table = TypeVar("_Table", ImageTable, VideoTable, GroupTable, VideoFrameTable)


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


def get_samples(
    session: Session, collection_id: UUID, sample_type: SampleType, query: SqlSampleQuery
) -> Sequence[_SampleTable]:
    """Get the samples of a collection that match a query.

    Raises:
        NotImplementedError: If the sample type has no SQL query.
    """
    if sample_type == SampleType.IMAGE:
        return get_images(session=session, collection_id=collection_id, query=query)
    if sample_type == SampleType.VIDEO:
        return get_videos(session=session, collection_id=collection_id, query=query)
    if sample_type == SampleType.GROUP:
        return _get_groups(session=session, collection_id=collection_id, query=query)
    if sample_type == SampleType.VIDEO_FRAME:
        return _get_video_frames(session=session, collection_id=collection_id, query=query)
    raise NotImplementedError(f"No SQL query for sample type {sample_type}.")


def get_images(session: Session, collection_id: UUID, query: SqlSampleQuery) -> list[ImageTable]:
    """Get the images of a collection that match a query. The default order is by creation."""
    order_by = query.order_by or [OrderByField(ImageSampleField.created_at)]
    statement = _select(table=ImageTable, collection_id=collection_id)
    return _get(session=session, statement=statement, query=replace(query, order_by=order_by))


def get_videos(session: Session, collection_id: UUID, query: SqlSampleQuery) -> list[VideoTable]:
    """Get the videos of a collection that match a query. The default order is by creation."""
    order_by = query.order_by or [OrderByField(VideoSampleField.created_at)]
    statement = _select(table=VideoTable, collection_id=collection_id)
    return _get(session=session, statement=statement, query=replace(query, order_by=order_by))


def _get_groups(session: Session, collection_id: UUID, query: SqlSampleQuery) -> list[GroupTable]:
    statement = _select(table=GroupTable, collection_id=collection_id)
    if not query.order_by:
        # The default order is by creation, as in the GUI.
        statement = statement.order_by(col(SampleTable.created_at), col(SampleTable.sample_id))
    return _get(session=session, statement=statement, query=query)


def _get_video_frames(
    session: Session, collection_id: UUID, query: SqlSampleQuery
) -> list[VideoFrameTable]:
    statement = _select(table=VideoFrameTable, collection_id=collection_id)
    if not query.order_by:
        statement = statement.join(VideoFrameTable.video).order_by(
            col(VideoTable.file_path_abs),
            col(VideoFrameTable.frame_number),
            col(SampleTable.sample_id),
        )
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
