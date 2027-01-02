"""Fakes for the tests of the SceneUpdate export."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.export.frame_marker import FrameMarks


class FakeFrameMarker:
    """A `FrameMarker` that returns fixed marks and records."""

    def __init__(
        self,
        marks_by_index: Mapping[int, FrameMarks],
        records: Sequence[tuple[str, dict[str, str]]],
    ) -> None:
        self._marks_by_index = marks_by_index
        self._records = list(records)
        self.tick_timestamps_ns: list[int] | None = None

    def mark_frames(
        self,
        session: Session,
        sequence_id: UUID,
        tick_timestamps_ns: Sequence[int],
    ) -> list[FrameMarks]:
        del session, sequence_id
        self.tick_timestamps_ns = list(tick_timestamps_ns)
        return [self._marks_by_index.get(i, FrameMarks()) for i in range(len(tick_timestamps_ns))]

    def metadata_records(
        self,
        session: Session,
        sequence_id: UUID,
    ) -> list[tuple[str, dict[str, str]]]:
        del session, sequence_id
        return self._records


class WrongLengthFrameMarker(FakeFrameMarker):
    """A `FrameMarker` that returns one mark too few."""

    def mark_frames(
        self, session: Session, sequence_id: UUID, tick_timestamps_ns: Sequence[int]
    ) -> list[FrameMarks]:
        return super().mark_frames(
            session=session,
            sequence_id=sequence_id,
            tick_timestamps_ns=tick_timestamps_ns,
        )[:-1]
