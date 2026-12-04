"""Run a dataset query through the active transport."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING, Any
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query import query_expr_conversion
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.order_by import OrderByExpression
from lightly_studio.core.dataset_query.query_expr_conversion import UnsupportedQueryError
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import QueryExpr
from lightly_studio.models.sample_query import (
    DEFAULT_PAGE_SIZE,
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
        query_expr = _to_image_query_expr(
            sample_type=sample_type,
            match_expression=match_expression,
            filters_sample_ids=filters_sample_ids,
        )
        sort = query_expr_conversion.to_sort_keys(order_by=order_by, sample_type=sample_type)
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
        query_expr = _to_image_query_expr(
            sample_type=sample_type,
            match_expression=match_expression,
            filters_sample_ids=filters_sample_ids,
        )
        sort = query_expr_conversion.to_sort_keys(order_by=order_by, sample_type=sample_type)
    except UnsupportedQueryError:
        if active_transport.is_remote():
            raise
        return None
    return SampleQueryRequest(query_expr=query_expr, sort=sort, offset=offset)


def iter_samples(
    collection_id: UUID, request: SampleQueryRequest, limit: int | None
) -> Iterator[ImageSample]:
    """Iterate over the samples of a query, one page at a time.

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
        page_annotations = PageAnnotations(sample_ids=[record.sample_id for record in page.samples])
        for record in page.samples:
            yield ImageSample(record=record, page_annotations=page_annotations)
        if page.next_cursor is None:
            return
        if remaining is not None:
            remaining -= len(page.samples)
        request = request.model_copy(update={"cursor": page.next_cursor, "offset": 0})


def get_embeddings(
    query: DatasetQuery[Any], embedding_model_name: str | None
) -> tuple[list[UUID], NDArray[np.float32]]:
    """Get the embeddings of the matching samples. See `DatasetQuery.to_embeddings`."""
    transport = active_transport.get_transport()
    request = query.build_export_request()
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
    tracking.track(
        event=tracking.EXPORT_TRIGGERED,
        properties={
            "source": "sdk",
            "export_format": "embeddings",
            "remote": active_transport.is_remote(),
        },
    )
    return sample_ids, embeddings


def _is_field_sort(key: SortKey | EvaluationMetricSortKey, table: str) -> bool:
    return isinstance(key, SortKey) and key.field.table == table


def _to_image_query_expr(
    sample_type: SampleType, match_expression: MatchExpression | None, filters_sample_ids: bool
) -> QueryExpr | None:
    if sample_type != SampleType.IMAGE or filters_sample_ids:
        raise UnsupportedQueryError("Only image queries without sample IDs are supported.")
    if match_expression is None:
        return None
    return query_expr_conversion.to_query_expr(
        match_expression=match_expression, sample_type=sample_type
    )
