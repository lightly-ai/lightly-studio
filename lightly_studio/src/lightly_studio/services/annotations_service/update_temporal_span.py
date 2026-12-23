"""Update the temporal span (start/end time) of an annotation."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType


def update_temporal_span(
    session: Session,
    annotation_id: UUID,
    start_time_s: float,
    end_time_s: float,
) -> AnnotationBaseTable:
    """Retrieve an annotation by its ID and update its temporal span.

    The update runs as one write block, see `recorder.record_writes`.

    Args:
        session: Database session.
        annotation_id: The annotation ID to update.
        start_time_s: The new start time in seconds.
        end_time_s: The new end time in seconds.

    Returns:
        The updated AnnotationBaseTable instance.
    """
    with recorder.record_writes(
        session=session, action_type=ActionType.ANNOTATION_UPDATE_TEMPORAL_SPAN
    ) as writes:
        writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id])
        return annotation_resolver.update_temporal_span(
            session=session,
            annotation_id=annotation_id,
            start_time_s=start_time_s,
            end_time_s=end_time_s,
        )
