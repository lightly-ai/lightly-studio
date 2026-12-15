"""Run a dataset query through the active transport."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query import query_expr_conversion
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.order_by import OrderByExpression
from lightly_studio.core.dataset_query.query_expr_conversion import UnsupportedQueryError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import QueryExpr
from lightly_studio.models.sample_query import (
    DEFAULT_PAGE_SIZE,
    AnySampleRecord,
    EvaluationMetricSortKey,
    SampleInclude,
    SampleQueryRequest,
    SortKey,
)
from lightly_studio.transport import active_transport

if TYPE_CHECKING:
    from lightly_studio.core.dataset_query.dataset_query import DatasetQuery

# The related data that a loop over samples loads for each page. The annotations of a page
# load on the first read, because they are slow to load.
ITER_INCLUDE = (SampleInclude.TAGS, SampleInclude.METADATA, SampleInclude.CAPTIONS)


@dataclass(frozen=True)
class _SupportedSampleTypes:
    sample_types: frozenset[SampleType]
    names: str


_EXPORT_SAMPLE_TYPES = _SupportedSampleTypes(
    sample_types=frozenset({SampleType.IMAGE, SampleType.VIDEO, SampleType.VIDEO_FRAME}),
    names="image, video and video frame",
)
_ITER_SAMPLE_TYPES = _SupportedSampleTypes(
    sample_types=frozenset({SampleType.IMAGE, SampleType.GROUP}), names="image and group"
)
_EMBEDDING_SAMPLE_TYPES = _SupportedSampleTypes(
    sample_types=frozenset({SampleType.IMAGE, SampleType.VIDEO, SampleType.VIDEO_FRAME}),
    names="image, video and video frame",
)


def build_request(
    sample_type: SampleType,
    match_expression: MatchExpression | None,
    order_by: Sequence[OrderByExpression],
    filters_sample_ids: bool,
    offset: int,
) -> SampleQueryRequest | None:
    """Build the request of a dataset query. None means the query uses SQL.

    Raises:
        UnsupportedQueryError: If the transport is remote and cannot send the query.
    """
    if not active_transport.use_transport_queries():
        return None
    try:
        query_expr, sort = _to_query_expr_and_sort(
            supported=_ITER_SAMPLE_TYPES,
            sample_type=sample_type,
            match_expression=match_expression,
            order_by=order_by,
            filters_sample_ids=filters_sample_ids,
        )
        needs_offset_paging = not all(
            _is_field_sort(key=key, table=sample_type.value) for key in sort
        )
        # Offset paging can skip samples that a loop changes, so local mode uses SQL.
        if needs_offset_paging and not active_transport.is_remote():
            return None
    except UnsupportedQueryError:
        if active_transport.is_remote():
            raise
        return None
    return SampleQueryRequest(
        query_expr=query_expr, sort=sort, offset=offset, include=list(ITER_INCLUDE)
    )


def build_export_request(
    sample_type: SampleType,
    match_expression: MatchExpression | None,
    order_by: Sequence[OrderByExpression],
    filters_sample_ids: bool,
    offset: int,
) -> SampleQueryRequest | None:
    """Build the request of an export. None means the export uses SQL.

    The export gets all samples in one request, so the request can use each sort.

    Raises:
        UnsupportedQueryError: If the transport is remote and cannot send the query.
    """
    try:
        query_expr, sort = _to_query_expr_and_sort(
            supported=_EXPORT_SAMPLE_TYPES,
            sample_type=sample_type,
            match_expression=match_expression,
            order_by=order_by,
            filters_sample_ids=filters_sample_ids,
        )
    except UnsupportedQueryError:
        if active_transport.is_remote():
            raise
        return None
    return SampleQueryRequest(query_expr=query_expr, sort=sort, offset=offset)


def build_embedding_request(
    sample_type: SampleType,
    match_expression: MatchExpression | None,
    order_by: Sequence[OrderByExpression],
    filters_sample_ids: bool,
    offset: int,
) -> SampleQueryRequest | None:
    """Build the request of an embedding download. None means the download uses SQL.

    As an export, the download gets all samples in one request. The samples can be images,
    videos or video frames.

    Raises:
        UnsupportedQueryError: If the transport is remote and cannot send the query.
    """
    try:
        query_expr, sort = _to_query_expr_and_sort(
            supported=_EMBEDDING_SAMPLE_TYPES,
            sample_type=sample_type,
            match_expression=match_expression,
            order_by=order_by,
            filters_sample_ids=filters_sample_ids,
        )
    except UnsupportedQueryError:
        if active_transport.is_remote():
            raise
        return None
    return SampleQueryRequest(query_expr=query_expr, sort=sort, offset=offset)


def iter_record_pages(
    collection_id: UUID, request: SampleQueryRequest, limit: int | None
) -> Iterator[list[AnySampleRecord]]:
    """Iterate over the pages of the sample records of a query.

    Args:
        collection_id: The ID of the collection.
        request: The request of the first page.
        limit: The maximum number of samples. None gets all samples.
    """
    transport = active_transport.get_transport()
    remaining = limit
    while remaining is None or remaining > 0:
        page_size = DEFAULT_PAGE_SIZE if remaining is None else min(remaining, DEFAULT_PAGE_SIZE)
        request = request.model_copy(update={"limit": page_size})
        page = transport.samples.query(collection_id=collection_id, request=request)
        yield page.samples
        if page.next_cursor is None:
            return
        if remaining is not None:
            remaining -= len(page.samples)
        request = request.model_copy(update={"cursor": page.next_cursor, "offset": 0})


def get_embeddings(
    query: DatasetQuery[Any], request: SampleQueryRequest | None, embedding_model_name: str | None
) -> tuple[list[UUID], NDArray[np.float32]]:
    """Get the embeddings of the matching samples. See `DatasetQuery.to_embeddings`.

    `request` is the request of `build_embedding_request`. None reads the samples with SQL.
    """
    transport = active_transport.get_transport()
    if request is None:
        sample_ids, embeddings = transport.embeddings.get_by_sample_ids(
            collection_id=query.dataset.collection_id,
            embedding_model_name=embedding_model_name,
            sample_ids=list(query.iter_sample_ids()),
        )
    else:
        sample_ids, embeddings = transport.embeddings.get(
            collection_id=query.dataset.collection_id,
            embedding_model_name=embedding_model_name,
            request=request,
            limit=query.slice_limit,
        )
    _track_export(export_format="embeddings")
    return sample_ids, embeddings


def get_metadata(query: DatasetQuery[Any]) -> dict[UUID, dict[str, Any]]:
    """Get the metadata of the matching samples. See `DatasetQuery.to_metadata`."""
    transport = active_transport.get_transport()
    # The metadata query of the transport supports only images.
    is_image_query = query.dataset.sample_type == SampleType.IMAGE
    if not is_image_query and active_transport.is_remote():
        raise UnsupportedQueryError("Only image queries without sample IDs are supported.")
    request = query.build_export_request() if is_image_query else None
    if request is None:
        metadata = transport.metadata.get(sample_ids=list(query.iter_sample_ids()))
    else:
        metadata = transport.metadata.query(
            collection_id=query.dataset.collection_id, request=request, limit=query.slice_limit
        )
    _track_export(export_format="metadata")
    return metadata


def _track_export(export_format: str) -> None:
    tracking.track(
        event=tracking.EXPORT_TRIGGERED,
        properties={
            "source": "sdk",
            "export_format": export_format,
            "remote": active_transport.is_remote(),
        },
    )


def _is_field_sort(key: SortKey | EvaluationMetricSortKey, table: str) -> bool:
    return isinstance(key, SortKey) and key.field.table == table


def _to_query_expr_and_sort(
    supported: _SupportedSampleTypes,
    sample_type: SampleType,
    match_expression: MatchExpression | None,
    order_by: Sequence[OrderByExpression],
    filters_sample_ids: bool,
) -> tuple[QueryExpr | None, list[SortKey | EvaluationMetricSortKey]]:
    """Convert the filter and the order of a query to the fields of a request.

    Raises:
        UnsupportedQueryError: If the sample type is not supported, the query filters by sample
            IDs, or the request cannot have the filter or the order.
    """
    if sample_type not in supported.sample_types or filters_sample_ids:
        raise UnsupportedQueryError(
            f"Only {supported.names} queries without sample IDs are supported."
        )
    query_expr = None
    if match_expression is not None:
        query_expr = query_expr_conversion.to_query_expr(
            match_expression=match_expression, sample_type=sample_type
        )
    sort = query_expr_conversion.to_sort_keys(order_by=order_by, sample_type=sample_type)
    return query_expr, sort
