"""SampleFilter class."""

from typing import Literal
from uuid import UUID

from sqlalchemy.orm import aliased
from sqlmodel import col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.core.dataset_query import query_translation
from lightly_studio.database import db_array
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation_label import AnnotationLabelTable
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_annotation_metric import EvaluationAnnotationMetricTable
from lightly_studio.models.evaluation_confusion_matrix import ConfusionCell
from lightly_studio.models.metadata import SampleMetadataTable
from lightly_studio.models.query_expr import QueryExpr
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.tag import TagTable
from lightly_studio.resolvers import named_filters
from lightly_studio.resolvers.annotations.annotations_filter import AnnotationsFilter
from lightly_studio.resolvers.metadata_resolver import metadata_filter
from lightly_studio.resolvers.metadata_resolver.metadata_filter import MetadataFilter
from lightly_studio.resolvers.region_sample_ids_filter import RegionSampleIdsFilter
from lightly_studio.type_definitions import QueryType


class SampleFilter(RegionSampleIdsFilter):
    """Encapsulates filter parameters for querying samples."""

    filter_type: Literal["sample"] = "sample"
    tag_ids: list[UUID] | None = None
    metadata_filters: list[MetadataFilter] | None = None
    sample_ids: list[UUID] | None = None
    has_captions: bool | None = None
    annotations_filter: AnnotationsFilter | None = None
    confusion_cell: ConfusionCell | None = None
    named_filters: dict[str, list[str]] | None = None
    """Chosen values by filter name. A sample must match all filters that have values."""

    # Query expression filter
    #
    # Adds an arbitrary "where" condition that can be expressed with QueryExpr.
    #
    # Important note: The expression can (and usually will) reference fields outside of SampleTable.
    # It is caller's responsibility to ensure that the necessary joins are present in the query
    # before applying this filter.
    query_expr: QueryExpr | None = None

    def apply(self, query: QueryType, sample_type: SampleType | None = None) -> QueryType:
        """Apply the filters to the given query."""
        query = self._apply_sample_ids_filter(query)
        query = self._apply_annotation_filters(query)
        query = self._apply_tag_filters(query)
        query = self._apply_confusion_cell_filter(query)
        query = self._apply_metadata_filters(query)
        query = self._apply_captions_filter(query)
        query = self._apply_named_filters(query=query)
        query = self._apply_region_sample_ids_filter(
            query, sample_id_column=col(SampleTable.sample_id)
        )
        return self._apply_query_expr_filter(query=query, sample_type=sample_type)

    def _apply_sample_ids_filter(self, query: QueryType) -> QueryType:
        if self.sample_ids:
            return query.where(
                db_array.in_array(column=col(SampleTable.sample_id), values=self.sample_ids)
            )
        return query

    def _apply_annotation_filters(self, query: QueryType) -> QueryType:
        if self.annotations_filter is None:
            return query
        return self.annotations_filter.apply_to_parent_sample_query(
            query=query,
            sample_id_column=col(SampleTable.sample_id),
        )

    def _apply_tag_filters(self, query: QueryType) -> QueryType:
        if not self.tag_ids:
            return query

        sample_ids_subquery = (
            select(SampleTable.sample_id)
            .join(SampleTable.tags)
            .where(db_array.in_array(column=col(TagTable.tag_id), values=self.tag_ids))
            .distinct()
        )
        return query.where(col(SampleTable.sample_id).in_(sample_ids_subquery))

    def _apply_confusion_cell_filter(self, query: QueryType) -> QueryType:
        if self.confusion_cell is None:
            return query
        # Compute the cell's samples once per query. With a low row estimate, Postgres can
        # otherwise run the subquery again for every row of the outer query, which takes
        # minutes on large datasets. MATERIALIZED is needed because Postgres inlines a CTE
        # that is used once. A correlated EXISTS, used elsewhere for this, made grid pages
        # much slower here.
        cell_samples = (
            self._build_confusion_cell_subquery(self.confusion_cell)
            .cte()
            .prefix_with("MATERIALIZED")
        )
        return query.where(col(SampleTable.sample_id).in_(select(cell_samples.c.sample_id)))

    def _build_confusion_cell_subquery(self, confusion_cell: ConfusionCell) -> SelectOfScalar[UUID]:
        # Resolve the cell to its samples with a subquery against the persisted
        # pairing metrics, joining annotation labels by name (unique per dataset).
        # Each side is handled independently: a real label inner-joins its
        # annotation/label and matches by name; a null label (synthetic margin bucket)
        # instead requires that side's annotation id to be NULL (false positive when gt
        # is null, false negative when pred is null). The model rejects the both-null
        # combination upstream.
        gt_annotation = aliased(AnnotationBaseTable)
        pred_annotation = aliased(AnnotationBaseTable)
        gt_label = aliased(AnnotationLabelTable)
        pred_label = aliased(AnnotationLabelTable)

        subquery = select(EvaluationAnnotationMetricTable.sample_id).where(
            col(EvaluationAnnotationMetricTable.evaluation_run_id)
            == confusion_cell.evaluation_run_id
        )

        if confusion_cell.gt_label is not None:
            subquery = (
                subquery.join(
                    gt_annotation,
                    col(EvaluationAnnotationMetricTable.gt_annotation_id)
                    == col(gt_annotation.sample_id),
                )
                .join(
                    gt_label,
                    col(gt_annotation.annotation_label_id) == col(gt_label.annotation_label_id),
                )
                .where(col(gt_label.annotation_label_name) == confusion_cell.gt_label)
            )
        else:
            subquery = subquery.where(
                col(EvaluationAnnotationMetricTable.gt_annotation_id).is_(None)
            )

        if confusion_cell.pred_label is not None:
            subquery = (
                subquery.join(
                    pred_annotation,
                    col(EvaluationAnnotationMetricTable.pred_annotation_id)
                    == col(pred_annotation.sample_id),
                )
                .join(
                    pred_label,
                    col(pred_annotation.annotation_label_id) == col(pred_label.annotation_label_id),
                )
                .where(col(pred_label.annotation_label_name) == confusion_cell.pred_label)
            )
        else:
            subquery = subquery.where(
                col(EvaluationAnnotationMetricTable.pred_annotation_id).is_(None)
            )

        return subquery.distinct()

    def _apply_metadata_filters(self, query: QueryType) -> QueryType:
        if self.metadata_filters:
            return metadata_filter.apply_metadata_filters(
                query,
                self.metadata_filters,
                metadata_model=SampleMetadataTable,
                metadata_join_condition=SampleMetadataTable.sample_id == SampleTable.sample_id,
            )
        return query

    def _apply_captions_filter(self, query: QueryType) -> QueryType:
        if self.has_captions is None:
            return query
        if self.has_captions:
            return query.where(col(SampleTable.captions).any())
        return query.where(~col(SampleTable.captions).any())

    def _apply_named_filters(self, query: QueryType) -> QueryType:
        for name, values in (self.named_filters or {}).items():
            condition = named_filters.build_condition(name=name, values=values)
            if condition is not None:
                query = query.where(condition)
        return query

    def _apply_query_expr_filter(
        self, query: QueryType, sample_type: SampleType | None = None
    ) -> QueryType:
        if self.query_expr is None:
            return query
        match_expression = query_translation.to_match_expression(
            expr=self.query_expr.match_expr, sample_type=sample_type
        )
        return query.where(match_expression.get())
