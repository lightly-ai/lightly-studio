"""Read the capture time coverage of the dynamic transform edges of a recording."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, func
from sqlmodel import Session, col, select

from lightly_studio.models.dynamic_transform import DynamicTransformCoverage, DynamicTransformTable

_EdgeFrames = tuple[str, str]


def get_coverage(
    session: Session,
    recording_id: UUID,
    start_ns: int,
    end_ns: int,
    max_gap_ns: int,
) -> list[DynamicTransformCoverage]:
    """Return when each edge (parent, child) has capture times in ``[start_ns, end_ns]``.

    A recording can have tens of thousands of edges, but few distinct edges. The
    database summarizes each distinct edge as its first and last capture time and the
    gaps between consecutive capture times, so the caller does not load each row.

    Args:
        session: The database session.
        recording_id: The recording the edges belong to.
        start_ns: The first capture time of the range, in nanoseconds.
        end_ns: The last capture time of the range, in nanoseconds.
        max_gap_ns: Two consecutive capture times of an edge that are further apart
            than this make a gap.

    Returns:
        One coverage for each edge with a capture time in the range, sorted by child
        and parent.
    """
    in_range = _in_range(recording_id=recording_id, start_ns=start_ns, end_ns=end_ns)
    gaps_by_edge = _gaps_by_edge(session=session, in_range=in_range, max_gap_ns=max_gap_ns)
    return [
        DynamicTransformCoverage(
            parent=parent,
            child=child,
            first_timestamp_ns=first_ns,
            last_timestamp_ns=last_ns,
            gap_starts_ns=[start for start, _ in gaps_by_edge.get((parent, child), [])],
            gap_ends_ns=[end for _, end in gaps_by_edge.get((parent, child), [])],
        )
        for parent, child, first_ns, last_ns in _spans(session=session, in_range=in_range)
    ]


def _in_range(recording_id: UUID, start_ns: int, end_ns: int) -> list[ColumnElement[bool]]:
    return [
        col(DynamicTransformTable.recording_id) == recording_id,
        col(DynamicTransformTable.timestamp_ns) >= start_ns,
        col(DynamicTransformTable.timestamp_ns) <= end_ns,
    ]


def _spans(
    session: Session, in_range: Sequence[ColumnElement[bool]]
) -> Sequence[tuple[str, str, int, int]]:
    """Return the parent, child, first and last capture time of each edge."""
    parent = col(DynamicTransformTable.parent)
    child = col(DynamicTransformTable.child)
    timestamp = col(DynamicTransformTable.timestamp_ns)
    return session.exec(
        select(parent, child, func.min(timestamp), func.max(timestamp))
        .where(*in_range)
        .group_by(parent, child)
        .order_by(child, parent)
    ).all()


def _gaps_by_edge(
    session: Session, in_range: Sequence[ColumnElement[bool]], max_gap_ns: int
) -> dict[_EdgeFrames, list[tuple[int, int]]]:
    """Return the gaps of each edge as (start, end) capture times, sorted by start."""
    parent = col(DynamicTransformTable.parent)
    child = col(DynamicTransformTable.child)
    timestamp = col(DynamicTransformTable.timestamp_ns)
    next_timestamp = func.lead(timestamp).over(partition_by=(parent, child), order_by=timestamp)
    consecutive = (
        select(parent, child, timestamp, next_timestamp.label("next_timestamp_ns"))
        .where(*in_range)
        .subquery()
    )
    gaps = session.exec(
        select(
            consecutive.c.parent,
            consecutive.c.child,
            consecutive.c.timestamp_ns,
            consecutive.c.next_timestamp_ns,
        )
        .where(consecutive.c.next_timestamp_ns - consecutive.c.timestamp_ns > max_gap_ns)
        .order_by(consecutive.c.timestamp_ns)
    ).all()
    gaps_by_edge: dict[_EdgeFrames, list[tuple[int, int]]] = {}
    for parent_frame_id, child_frame_id, start_ns, end_ns in gaps:
        gaps_by_edge.setdefault((parent_frame_id, child_frame_id), []).append((start_ns, end_ns))
    return gaps_by_edge
