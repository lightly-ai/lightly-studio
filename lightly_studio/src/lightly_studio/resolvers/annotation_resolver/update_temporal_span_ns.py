"""Module for updating the nanosecond temporal span of an annotation."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.temporal_span import MAX_TIME_NS
from lightly_studio.resolvers import annotation_resolver


def update_temporal_span_ns(
    session: Session,
    annotation_id: UUID,
    start_time_ns: int,
    end_time_ns: int,
) -> AnnotationBaseTable:
    """Update the nanosecond temporal span of an annotation.

    Args:
        session: Database session for executing the operation.
        annotation_id: UUID of the annotation to update.
        start_time_ns: New start time in nanoseconds.
        end_time_ns: New end time in nanoseconds.

    Returns:
        The updated annotation with the new temporal span.

    Raises:
        ValueError: If the annotation is not found, has no nanosecond temporal span, or the
            span is invalid.
    """
    if start_time_ns < 0:
        raise ValueError("start_time_ns must be non-negative.")
    if end_time_ns > MAX_TIME_NS:
        raise ValueError(f"end_time_ns must be at most {MAX_TIME_NS}.")
    if start_time_ns >= end_time_ns:
        raise ValueError("start_time_ns must be less than end_time_ns.")

    annotation = annotation_resolver.get_by_id(session=session, annotation_id=annotation_id)
    if not annotation:
        raise ValueError(f"Annotation with ID {annotation_id} not found.")
    span = annotation.temporal_span_details
    if span is None or span.start_time_ns is None:
        raise ValueError("Annotation does not have a nanosecond temporal span to update.")

    try:
        span.start_time_ns = start_time_ns
        span.end_time_ns = end_time_ns
        session.add(span)
        session.commit()
        session.refresh(annotation)
        return annotation
    except Exception:
        session.rollback()
        raise
