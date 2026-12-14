"""A recorder for tests that keeps each block it tracks."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override

from lightly_studio.change_log.recorder import ChangeRecorder, CreatedAnnotations


@dataclass
class TrackedBlock:
    """One block that `ListRecorder.track_annotations` ran to its end."""

    session: Session
    action_type: str
    annotation_ids: Sequence[UUID]
    created_ids: set[UUID] = field(default_factory=set)


class ListRecorder(ChangeRecorder):
    """Keeps each block that ends without an error, with the IDs it got and created."""

    def __init__(self) -> None:
        self.calls: list[TrackedBlock] = []

    @override
    @contextmanager
    def track_annotations(
        self, session: Session, action_type: str, annotation_ids: Sequence[UUID]
    ) -> Iterator[CreatedAnnotations]:
        created = CreatedAnnotations()
        yield created
        self.calls.append(
            TrackedBlock(
                session=session,
                action_type=action_type,
                annotation_ids=list(annotation_ids),
                created_ids=set(created.annotation_ids),
            )
        )
