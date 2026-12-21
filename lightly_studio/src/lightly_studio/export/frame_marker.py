"""The hook that lets a caller mark frames and add metadata records in the SceneUpdate export."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlmodel import Session


@dataclass(frozen=True)
class FrameMarks:
    """What the export does to one frame, on top of its stored tags and cuboids.

    Attributes:
        extra_tags: Tag names that the export adds to the stored tags of the frame.
        writes_cuboids: Whether the cuboids of the frame are written. A frame with `False`
            is written without cuboids, and its cuboids are not mapped to the target frame.
    """

    extra_tags: tuple[str, ...] = ()
    writes_cuboids: bool = True


class FrameMarker(Protocol):
    """Marks the frames of a sequence and adds metadata records to its annotation file."""

    def mark_frames(
        self, session: Session, sequence_id: UUID, tick_timestamps_ns: Sequence[int]
    ) -> list[FrameMarks]:
        """Returns the marks of the frames of one sequence.

        Args:
            session: The database session.
            sequence_id: The sequence sample ID.
            tick_timestamps_ns: The sweep timestamp of each frame, in `seq_number` order.

        Returns:
            One `FrameMarks` per timestamp, in the same order.
        """
        ...

    def metadata_records(
        self, session: Session, sequence_id: UUID
    ) -> list[tuple[str, dict[str, str]]]:
        """Returns the extra metadata records of one sequence's annotation file.

        Args:
            session: The database session.
            sequence_id: The sequence sample ID.

        Returns:
            `(name, data)` pairs, written after the metadata records of the recording.
        """
        ...
