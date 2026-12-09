"""Utility functions for building database queries."""

from typing import Literal
from uuid import UUID

from sqlalchemy import ColumnElement, and_, or_
from sqlalchemy.orm import aliased
from sqlmodel import col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.models.collection import SampleType
from lightly_studio.models.range import FloatRange
from lightly_studio.models.video import VideoFrameTable, VideoTable
from lightly_studio.resolvers.annotations.annotations_filter import AnnotationsFilter
from lightly_studio.resolvers.grid_filter_base import GridFilterBase
from lightly_studio.resolvers.image_filter import FilterDimensions
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from lightly_studio.type_definitions import QueryType


class VideoFilter(GridFilterBase):
    """Encapsulates filter parameters for querying videos."""

    filter_type: Literal["video"] = "video"
    width: FilterDimensions | None = None
    height: FilterDimensions | None = None
    fps: FloatRange | None = None
    duration_s: FloatRange | None = None
    sample_filter: SampleFilter | None = None
    frame_annotation_filter: AnnotationsFilter | None = None

    def apply(self, query: QueryType) -> QueryType:
        """Apply the filters to the given query."""
        query = self._apply_width_and_height_filters(query)
        query = self._apply_fps_filters(query)
        query = self._apply_duration_filters(query)

        if self.sample_filter:
            query = self.sample_filter.apply(query=query, sample_type=SampleType.VIDEO)
        if self.frame_annotation_filter is not None:
            query = self._apply_annotation_filter(query)

        return query

    def _apply_width_and_height_filters(self, query: QueryType) -> QueryType:
        if self.width:
            if self.width.min is not None:
                query = query.where(VideoTable.width >= self.width.min)
            if self.width.max is not None:
                query = query.where(VideoTable.width <= self.width.max)
        if self.height:
            if self.height.min is not None:
                query = query.where(VideoTable.height >= self.height.min)
            if self.height.max is not None:
                query = query.where(VideoTable.height <= self.height.max)
        return query

    def _apply_fps_filters(self, query: QueryType) -> QueryType:
        min_fps = self.fps.min if self.fps and self.fps.min is not None else None
        max_fps = self.fps.max if self.fps and self.fps.max is not None else None

        if min_fps is not None:
            query = query.where(VideoTable.fps >= min_fps)

        if max_fps is not None:
            query = query.where(VideoTable.fps <= max_fps)

        return query

    def _apply_duration_filters(self, query: QueryType) -> QueryType:
        min_duration_s = (
            self.duration_s.min if self.duration_s and self.duration_s.min is not None else None
        )

        max_duration_s = (
            self.duration_s.max if self.duration_s and self.duration_s.max is not None else None
        )

        if min_duration_s is not None:
            query = query.where(col(VideoTable.duration_s) >= min_duration_s)

        if max_duration_s is not None:
            query = query.where(col(VideoTable.duration_s) <= max_duration_s)

        return query

    def _apply_annotation_filter(self, query: QueryType) -> QueryType:
        """For videos, annotation filters match frame or direct video annotations.

        A video is unannotated only if neither the video nor one of its frames has an
        annotation in the selected annotation sources.
        """
        annotations_filter = self.frame_annotation_filter
        if annotations_filter is None:
            raise RuntimeError("Expected `self.frame_annotation_filter` to be set.")

        is_matching = _has_matching_video_or_frame_annotation(annotations_filter=annotations_filter)
        if not annotations_filter.include_unannotated_samples:
            return query.where(is_matching)
        is_unannotated = _has_no_video_or_frame_annotation_in_sources(
            annotations_filter=annotations_filter
        )
        if not annotations_filter.has_annotation_predicates():
            return query.where(is_unannotated)
        return query.where(or_(is_matching, is_unannotated))

    def _select_sample_ids(self) -> SelectOfScalar[UUID]:
        return select(VideoTable.sample_id).join(VideoTable.sample)


def _has_matching_video_or_frame_annotation(
    annotations_filter: AnnotationsFilter,
) -> ColumnElement[bool]:
    """Whether the video or one of its frames has an annotation that matches the filter."""
    frame = aliased(VideoFrameTable)
    has_matching_frame = (
        select(frame.sample_id)
        .where(col(frame.parent_sample_id) == col(VideoTable.sample_id))
        .where(annotations_filter.has_matching_annotation(parent_sample_id=col(frame.sample_id)))
        .exists()
    )
    return or_(
        annotations_filter.has_matching_annotation(parent_sample_id=col(VideoTable.sample_id)),
        has_matching_frame,
    )


def _has_no_video_or_frame_annotation_in_sources(
    annotations_filter: AnnotationsFilter,
) -> ColumnElement[bool]:
    """Whether neither the video nor its frames have an annotation in the selected sources.

    Written as NOT EXISTS AND NOT EXISTS, so that PostgreSQL plans each as an anti-join.
    It does not for NOT (EXISTS OR EXISTS).
    """
    frame = aliased(VideoFrameTable)
    has_annotated_frame = (
        select(frame.sample_id)
        .where(col(frame.parent_sample_id) == col(VideoTable.sample_id))
        .where(annotations_filter.has_annotation_in_sources(parent_sample_id=col(frame.sample_id)))
        .exists()
    )
    return and_(
        ~annotations_filter.has_annotation_in_sources(parent_sample_id=col(VideoTable.sample_id)),
        ~has_annotated_frame,
    )
