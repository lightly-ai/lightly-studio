"""Query the samples of a collection.

The pages of image, video, video frame and group samples use keyset paging for sorts on sample
fields. Sorts on nullable fields, on metadata or on evaluation metrics use offset paging, because
their values can be NULL or of mixed types. With offset paging, a page can skip or repeat samples
if samples change between the requests.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, TypeVar
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import ColumnElement, and_, or_, orm
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.core.dataset_query import query_translation, sort_translation
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.order_by import OrderByExpression
from lightly_studio.errors import QueryExprError
from lightly_studio.models.annotation.annotation_base import AnnotationView
from lightly_studio.models.caption import CaptionView
from lightly_studio.models.collection import SampleType
from lightly_studio.models.group import GroupTable
from lightly_studio.models.image import ImageTable
from lightly_studio.models.query_expr import (
    ANNOTATION_TABLES,
    FieldRef,
    QueryExpr,
    VideoEventMatchExpr,
    VideoFrameMatchExpr,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import (
    AnySampleRecord,
    EvaluationMetricSortKey,
    GroupSampleRecord,
    ImageSampleRecord,
    MetadataRecord,
    RecordSampleType,
    SampleInclude,
    SamplePage,
    SampleQueryRequest,
    SortKey,
    VideoFrameSampleRecord,
    VideoSampleRecord,
)
from lightly_studio.models.sort_direction import SortDirection
from lightly_studio.models.video import VideoFrameTable, VideoTable
from lightly_studio.resolvers import (
    annotation_resolver,
    caption_resolver,
    collection_resolver,
    metadata_resolver,
    tag_resolver,
)
from lightly_studio.services.sample_services import sample_query_cursor

_DEFAULT_SORT_KEY = SortKey(field=FieldRef(table="image", name="created_at"))
_DEFAULT_VIDEO_SORT_KEY = SortKey(field=FieldRef(table="video", name="created_at"))
_IncludeLoader = Callable[[Session, Sequence[UUID]], Mapping[UUID, object]]
_Table = TypeVar("_Table", bound=ImageTable | VideoTable | VideoFrameTable | GroupTable)
_PagedTable = TypeVar("_PagedTable", bound=ImageTable | VideoTable | VideoFrameTable | GroupTable)
_TABLES: dict[SampleType, type[ImageTable | VideoTable | VideoFrameTable | GroupTable]] = {
    SampleType.IMAGE: ImageTable,
    SampleType.VIDEO: VideoTable,
    SampleType.VIDEO_FRAME: VideoFrameTable,
    SampleType.GROUP: GroupTable,
}
# The match expressions whose criteria use the fields of another table.
_SCOPED_TABLES: Mapping[type[BaseModel], str] = {
    **ANNOTATION_TABLES,
    VideoEventMatchExpr: "event",
    VideoFrameMatchExpr: "video_frame",
}
# The fields of the parent video are valid in the scope of its frames.
_RELATED_TABLES: Mapping[str, frozenset[str]] = {"video_frame": frozenset({"parent_video"})}


@dataclass(frozen=True)
class _SortColumn:
    table: type[ImageTable | VideoTable | VideoFrameTable | GroupTable | SampleTable]
    name: str
    ascending: bool

    @property
    def column(self) -> Any:
        return col(getattr(self.table, self.name))

    def value(self, row: ImageTable | VideoTable | VideoFrameTable | GroupTable) -> Any:
        """Get the value of the column for a row whose sample and parent video are loaded."""
        if self.table is SampleTable:
            return getattr(row.sample, self.name)
        if self.table is VideoTable and isinstance(row, VideoFrameTable):
            return getattr(row.video, self.name)
        return getattr(row, self.name)


@dataclass(frozen=True)
class _PagedSampleType:
    """A sample type that `query_samples` supports.

    Attributes:
        sample_type: The sample type.
        table: The table of the samples.
        record_class: The record class of the samples.
        sort_tables: The fields that keyset paging can sort by, with the table of each field.
        default_sort_columns: The sort of a request without sort keys. The sample ID breaks ties.
    """

    sample_type: RecordSampleType
    table: type[ImageTable | VideoTable | VideoFrameTable | GroupTable]
    record_class: type[
        ImageSampleRecord | VideoSampleRecord | VideoFrameSampleRecord | GroupSampleRecord
    ]
    sort_tables: Mapping[str, type[ImageTable | VideoTable | VideoFrameTable | SampleTable]]
    default_sort_columns: tuple[_SortColumn, ...]


_IMAGE_PAGED_TYPE = _PagedSampleType(
    sample_type=SampleType.IMAGE,
    table=ImageTable,
    record_class=ImageSampleRecord,
    sort_tables=dict.fromkeys(
        ("file_name", "file_path_abs", "created_at", "width", "height"), ImageTable
    ),
    default_sort_columns=(_SortColumn(table=ImageTable, name="created_at", ascending=True),),
)
# A video has no creation time of its own, so it uses the time of its sample.
_VIDEO_PAGED_TYPE = _PagedSampleType(
    sample_type=SampleType.VIDEO,
    table=VideoTable,
    record_class=VideoSampleRecord,
    sort_tables={
        **dict.fromkeys(("file_name", "file_path_abs", "width", "height", "fps"), VideoTable),
        "created_at": SampleTable,
    },
    default_sort_columns=(_SortColumn(table=SampleTable, name="created_at", ascending=True),),
)
# The default order of video frames is the order of `get_sample_ids`.
_VIDEO_FRAME_PAGED_TYPE = _PagedSampleType(
    sample_type=SampleType.VIDEO_FRAME,
    table=VideoFrameTable,
    record_class=VideoFrameSampleRecord,
    sort_tables=dict.fromkeys(
        ("frame_number", "frame_timestamp_s", "frame_timestamp_pts", "rotation_deg"),
        VideoFrameTable,
    ),
    default_sort_columns=(
        _SortColumn(table=VideoTable, name="file_path_abs", ascending=True),
        _SortColumn(table=VideoFrameTable, name="frame_number", ascending=True),
    ),
)
# The default order of groups is by creation, as in the GUI.
_GROUP_PAGED_TYPE = _PagedSampleType(
    sample_type=SampleType.GROUP,
    table=GroupTable,
    record_class=GroupSampleRecord,
    sort_tables={},
    default_sort_columns=(_SortColumn(table=SampleTable, name="created_at", ascending=True),),
)
_PAGED_TYPES: dict[SampleType, _PagedSampleType] = {
    paged.sample_type: paged
    for paged in (
        _IMAGE_PAGED_TYPE,
        _VIDEO_PAGED_TYPE,
        _VIDEO_FRAME_PAGED_TYPE,
        _GROUP_PAGED_TYPE,
    )
}


def query_samples(session: Session, collection_id: UUID, request: SampleQueryRequest) -> SamplePage:
    """Get one page of the image, video, video frame or group samples that match a request.

    Without a sort, images, videos and groups are in order of creation and video frames are in
    order of video path and frame number.

    Raises:
        ValueError: If the collection does not exist, its samples are not images, videos, video
            frames or groups, or the cursor is not valid.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    paged = _get_paged_sample_type(session=session, collection_id=collection_id)
    hash_ = sample_query_cursor.query_hash(collection_id=collection_id, request=request)
    query = _filtered_query(
        table=paged.table,
        sample_type=paged.sample_type,
        collection_id=collection_id,
        request=request,
    ).options(orm.contains_eager(paged.table.sample))
    if paged.table is VideoFrameTable:
        query = query.join(VideoFrameTable.video).options(
            orm.contains_eager(VideoFrameTable.video).selectinload(VideoTable.sample)
        )
    if any(sort_translation.needs_offset_paging(key=key) for key in request.sort):
        page, next_cursor = _offset_page(
            session=session,
            query=query,
            sample_type=paged.sample_type,
            request=request,
            query_hash=hash_,
        )
    else:
        page, next_cursor = _keyset_page(
            session=session, query=query, paged=paged, request=request, query_hash=hash_
        )
    sample_ids = [row.sample_id for row in page]
    included = get_included_fields(session=session, sample_ids=sample_ids, include=request.include)
    records: list[AnySampleRecord] = [
        paged.record_class.model_validate({**_row_fields(row=row), **included[row.sample_id]})
        for row in page
    ]
    return SamplePage(sample_type=paged.sample_type, samples=records, next_cursor=next_cursor)


def get_sample_ids(
    session: Session,
    collection_id: UUID,
    sample_type: SampleType,
    request: SampleQueryRequest,
    limit: int | None,
) -> list[UUID]:
    """Get the IDs of the samples of a collection that match a request, in sort order.

    The samples are images, videos, video frames or groups. Without a sort, images, videos and
    groups are in order of creation and video frames are in order of video path and frame number,
    as in the SQL path of the dataset query. The IDs start after `request.offset` samples.
    `limit` sets the maximum number of IDs, and None gets all. The `cursor` and the `limit` of
    the request are not used.

    Raises:
        ValueError: If the sample type is not supported.
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    if sample_type not in _TABLES:
        raise ValueError(f"The sample query does not support samples of type {sample_type.value}.")
    query = _sorted_query(
        table=_TABLES[sample_type],
        sample_type=sample_type,
        collection_id=collection_id,
        request=request,
    )
    sample_ids = query.with_only_columns(col(SampleTable.sample_id))
    return list(session.scalars(sample_ids.offset(request.offset).limit(limit)).all())


def get_sample_type(session: Session, collection_id: UUID) -> SampleType:
    """Get the sample type of a collection that `get_sample_ids` supports.

    Raises:
        ValueError: If the collection does not exist, or its samples are not images, videos, video
            frames or groups.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None or collection.sample_type not in _TABLES:
        raise ValueError(
            f"Collection {collection_id} is not an image, video, video frame or group collection."
        )
    return collection.sample_type


def check_image_collection(session: Session, collection_id: UUID) -> None:
    """Make sure that the collection exists and is an image collection.

    Raises:
        ValueError: If the collection does not exist or is not an image collection.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None or collection.sample_type != SampleType.IMAGE:
        raise ValueError(f"Collection {collection_id} is not an image collection.")


def get_images(
    session: Session, collection_id: UUID, request: SampleQueryRequest, limit: int | None
) -> list[ImageTable]:
    """Get the image samples of a collection that match a request, with their samples loaded.

    The sort, the offset and `limit` work as in `get_sample_ids`.

    Raises:
        QueryExprError: If the filter or the sort uses an unknown field.
    """
    query = _sorted_query(
        table=ImageTable, sample_type=SampleType.IMAGE, collection_id=collection_id, request=request
    )
    query = query.options(orm.contains_eager(ImageTable.sample))
    return list(session.exec(query.offset(request.offset).limit(limit)).all())


def get_included_fields(
    session: Session, sample_ids: Sequence[UUID], include: Sequence[SampleInclude]
) -> dict[UUID, dict[str, Any]]:
    """Get the record fields of the included data, for each sample ID."""
    fields: dict[UUID, dict[str, Any]] = {sample_id: {} for sample_id in sample_ids}
    for item in set(include):
        values = _INCLUDE_LOADERS[item](session, sample_ids)
        for sample_id in sample_ids:
            fields[sample_id][item.value] = values[sample_id]
    return fields


def _row_fields(row: ImageTable | VideoTable | VideoFrameTable | GroupTable) -> dict[str, Any]:
    """Get the record fields of a row, with the parent video of a video frame."""
    fields = {
        # An image keeps its own creation times.
        **row.sample.model_dump(include={"collection_id", "created_at", "updated_at"}),
        **row.model_dump(),
    }
    if isinstance(row, VideoFrameTable):
        fields["video"] = _row_fields(row=row.video)
    return fields


def _get_paged_sample_type(session: Session, collection_id: UUID) -> _PagedSampleType:
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None or collection.sample_type not in _PAGED_TYPES:
        raise ValueError(
            f"Collection {collection_id} is not an image, video, video frame or group collection."
        )
    return _PAGED_TYPES[collection.sample_type]


def _keyset_page(
    session: Session,
    query: SelectOfScalar[_PagedTable],
    paged: _PagedSampleType,
    request: SampleQueryRequest,
    query_hash: str,
) -> tuple[Sequence[_PagedTable], str | None]:
    sort_columns = _sort_columns(sort=request.sort, paged=paged)
    if request.cursor is not None:
        after = sample_query_cursor.decode(cursor=request.cursor, query_hash=query_hash)
        query = query.where(_after(sort_columns=sort_columns, values=after))
    query = query.order_by(*(c.column if c.ascending else c.column.desc() for c in sort_columns))
    offset = request.offset if request.cursor is None else 0
    rows = session.exec(query.offset(offset).limit(request.limit + 1)).all()
    page = rows[: request.limit]
    next_cursor = None
    if len(rows) > request.limit:
        after = [c.value(row=page[-1]) for c in sort_columns]
        next_cursor = sample_query_cursor.encode(query_hash=query_hash, after=after)
    return page, next_cursor


def _offset_page(
    session: Session,
    query: SelectOfScalar[_PagedTable],
    sample_type: RecordSampleType,
    request: SampleQueryRequest,
    query_hash: str,
) -> tuple[Sequence[_PagedTable], str | None]:
    offset = request.offset
    if request.cursor is not None:
        offset = sample_query_cursor.decode_offset(cursor=request.cursor, query_hash=query_hash)
    for key in request.sort:
        query = _to_order_by(key=key, table=sample_type.value).apply(query=query)
    # The sample ID breaks ties, as in the SQL path of the dataset query.
    query = query.order_by(col(SampleTable.sample_id))
    rows = session.exec(query.offset(offset).limit(request.limit + 1)).all()
    page = rows[: request.limit]
    next_cursor = None
    if len(rows) > request.limit:
        next_offset = offset + len(page)
        next_cursor = sample_query_cursor.encode_offset(query_hash=query_hash, offset=next_offset)
    return page, next_cursor


def _to_match_expression(query_expr: QueryExpr, sample_type: SampleType) -> MatchExpression:
    """Translate a query expression on samples of the sample type to a match expression.

    Raises:
        QueryExprError: If the expression uses a field that is not valid for the sample type.
    """
    _check_filter_fields(value=query_expr, table=sample_type.value)
    return query_translation.to_match_expression(
        expr=query_expr.match_expr, sample_type=sample_type
    )


def _filtered_query(
    table: type[_Table], sample_type: SampleType, collection_id: UUID, request: SampleQueryRequest
) -> SelectOfScalar[_Table]:
    query = (
        select(table)
        .join(SampleTable, col(SampleTable.sample_id) == col(table.sample_id))
        .where(SampleTable.collection_id == collection_id)
    )
    if request.query_expr is None:
        return query
    match = _to_match_expression(query_expr=request.query_expr, sample_type=sample_type)
    return query.where(match.get())


def _sorted_query(
    table: type[_Table], sample_type: SampleType, collection_id: UUID, request: SampleQueryRequest
) -> SelectOfScalar[_Table]:
    query = _filtered_query(
        table=table, sample_type=sample_type, collection_id=collection_id, request=request
    )
    if not request.sort:
        query = _default_order(query=query, sample_type=sample_type)
    for key in request.sort:
        query = _to_order_by(key=key, table=sample_type.value).apply(query=query)
    return query.order_by(col(SampleTable.sample_id))


def _default_order(
    query: SelectOfScalar[_Table], sample_type: SampleType
) -> SelectOfScalar[_Table]:
    """Order as `dataset_query_service.get_samples` does without a sort."""
    if sample_type == SampleType.IMAGE:
        return _to_order_by(key=_DEFAULT_SORT_KEY, table="image").apply(query=query)
    if sample_type == SampleType.VIDEO:
        return _to_order_by(key=_DEFAULT_VIDEO_SORT_KEY, table="video").apply(query=query)
    if sample_type == SampleType.VIDEO_FRAME:
        return query.join(VideoFrameTable.video).order_by(
            col(VideoTable.file_path_abs), col(VideoFrameTable.frame_number)
        )
    return query.order_by(col(SampleTable.created_at))


def _check_filter_fields(value: object, table: str) -> None:
    """Reject fields of tables that are not in the scope of the expression."""
    if isinstance(value, FieldRef):
        if value.table != table and value.table not in _RELATED_TABLES.get(table, frozenset()):
            raise QueryExprError(f"The field {value.table}.{value.name} is not valid here.")
        return
    if isinstance(value, BaseModel):
        scope = _SCOPED_TABLES.get(type(value), table)
        for child in vars(value).values():
            _check_filter_fields(value=child, table=scope)
    elif isinstance(value, list):
        for child in value:
            _check_filter_fields(value=child, table=table)


def _sort_columns(
    sort: Sequence[SortKey | EvaluationMetricSortKey], paged: _PagedSampleType
) -> list[_SortColumn]:
    columns = [] if sort else list(paged.default_sort_columns)
    for key in sort:
        columns.append(_to_sort_column(key=key, paged=paged))
    # The sample ID breaks ties, so the order is total and no sample is skipped.
    columns.append(_SortColumn(table=paged.table, name="sample_id", ascending=True))
    return columns


def _to_sort_column(key: SortKey | EvaluationMetricSortKey, paged: _PagedSampleType) -> _SortColumn:
    """Get the column of a sort key that keyset paging can use."""
    if isinstance(key, EvaluationMetricSortKey):
        raise QueryExprError("Keyset paging cannot sort by an evaluation metric.")
    table = paged.sort_tables.get(key.field.name)
    if key.field.table != paged.sample_type.value or table is None:
        raise QueryExprError(f"Unsupported sort field: {key.field.table}.{key.field.name}")
    return _SortColumn(
        table=table, name=key.field.name, ascending=key.direction == SortDirection.asc
    )


def _to_order_by(key: SortKey | EvaluationMetricSortKey, table: str) -> OrderByExpression:
    if isinstance(key, EvaluationMetricSortKey):
        return sort_translation.evaluation_metric_sort_to_order_by(
            evaluation_run_name=key.run_name, metric_name=key.metric_name, direction=key.direction
        )
    if key.field.table not in {table, "metadata"}:
        raise QueryExprError(f"Unknown sort field: {key.field.table}.{key.field.name}")
    return sort_translation.sort_to_order_by(
        key=(key.field.table, key.field.name), direction=key.direction
    )


def _after(sort_columns: Sequence[_SortColumn], values: Sequence[Any]) -> ColumnElement[bool]:
    """Match the rows that come after `values` in the sort order."""
    if len(values) != len(sort_columns):
        raise ValueError("The cursor is not valid.")
    try:
        parsed = [_CURSOR_PARSERS[c.name](value) for c, value in zip(sort_columns, values)]
    except (OverflowError, TypeError, ValueError) as error:
        raise ValueError("The cursor is not valid.") from error
    clauses = []
    for index, sort_column in enumerate(sort_columns):
        equal = [c.column == v for c, v in zip(sort_columns[:index], parsed[:index])]
        value = parsed[index]
        beyond = sort_column.column > value if sort_column.ascending else sort_column.column < value
        clauses.append(and_(*equal, beyond))
    return or_(*clauses)


def _tag_names(session: Session, sample_ids: Sequence[UUID]) -> dict[UUID, list[str]]:
    names = tag_resolver.get_names_by_sample_ids(session=session, sample_ids=sample_ids)
    return {sample_id: names.get(sample_id, []) for sample_id in sample_ids}


def _metadata(session: Session, sample_ids: Sequence[UUID]) -> dict[UUID, MetadataRecord]:
    rows = metadata_resolver.get_by_sample_ids(session=session, sample_ids=sample_ids)
    # Copy the values, so that a change to the record does not change the cached row.
    metadata_by_sample_id = {
        row.sample_id: MetadataRecord(
            data=copy.deepcopy(row.data), metadata_schema=copy.deepcopy(row.metadata_schema)
        )
        for row in rows
    }
    return {
        sample_id: metadata_by_sample_id.get(sample_id, MetadataRecord())
        for sample_id in sample_ids
    }


def _captions(session: Session, sample_ids: Sequence[UUID]) -> dict[UUID, list[CaptionView]]:
    captions: dict[UUID, list[CaptionView]] = {sample_id: [] for sample_id in sample_ids}
    for caption in caption_resolver.get_by_parent_sample_ids(
        session=session, parent_sample_ids=sample_ids
    ):
        captions[caption.parent_sample_id].append(CaptionView.model_validate(caption))
    return captions


def _annotations(session: Session, sample_ids: Sequence[UUID]) -> dict[UUID, list[AnnotationView]]:
    annotations: dict[UUID, list[AnnotationView]] = {sample_id: [] for sample_id in sample_ids}
    for annotation in annotation_resolver.get_all_by_parent_sample_ids(
        session=session, parent_sample_ids=sample_ids, load_view_relationships=True
    ):
        view = AnnotationView.from_annotation_table(annotation=annotation)
        annotations[annotation.parent_sample_id].append(view)
    return annotations


def _parse_int(value: Any) -> int:
    if type(value) is not int:
        raise TypeError("The cursor value is not an integer.")
    return value


def _parse_float(value: Any) -> float:
    if type(value) not in {float, int}:
        raise TypeError("The cursor value is not a number.")
    return float(value)


def _parse_str(value: Any) -> str:
    if not isinstance(value, str):
        raise TypeError("The cursor value is not a string.")
    return value


def _parse_uuid(value: Any) -> UUID:
    return UUID(_parse_str(value=value))


# The include value is the record field name. Each loader gets the data of a whole page at once.
_INCLUDE_LOADERS: dict[SampleInclude, _IncludeLoader] = {
    SampleInclude.TAGS: _tag_names,
    SampleInclude.METADATA: _metadata,
    SampleInclude.CAPTIONS: _captions,
    SampleInclude.ANNOTATIONS: _annotations,
}
_CURSOR_PARSERS: dict[str, Callable[[Any], Any]] = {
    "file_name": _parse_str,
    "file_path_abs": _parse_str,
    "created_at": datetime.fromisoformat,
    "width": _parse_int,
    "height": _parse_int,
    "fps": _parse_float,
    "frame_number": _parse_int,
    "frame_timestamp_s": _parse_float,
    "frame_timestamp_pts": _parse_int,
    "rotation_deg": _parse_int,
    "sample_id": _parse_uuid,
}
