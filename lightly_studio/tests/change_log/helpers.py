"""A recorder for tests that keeps each block it tracks."""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override

from lightly_studio.change_log.action_type import AnnotationAction
from lightly_studio.change_log.recorder import ChangeRecorder, CreatedAnnotations


@dataclass
class TrackedBlock:
    """One block that `ListRecorder.track_annotations` ran to its end."""

    session: Session
    action_type: AnnotationAction
    annotation_ids: list[UUID]
    created_ids: set[UUID] = field(default_factory=set)


class ListRecorder(ChangeRecorder):
    """Keeps each block that ends without an error, with the IDs it got and created."""

    def __init__(self) -> None:
        self.blocks: list[TrackedBlock] = []

    @override
    @contextlib.contextmanager
    def track_annotations(
        self,
        session: Session,
        action_type: AnnotationAction,
        annotation_ids: Collection[UUID],
    ) -> Iterator[CreatedAnnotations]:
        created = CreatedAnnotations()
        # Copied before the block, because a real recorder reads the annotations before it too.
        ids_before_block = list(annotation_ids)
        yield created
        self.blocks.append(
            TrackedBlock(
                session=session,
                action_type=action_type,
                annotation_ids=ids_before_block,
                created_ids=set(created.annotation_ids),
            )
        )
