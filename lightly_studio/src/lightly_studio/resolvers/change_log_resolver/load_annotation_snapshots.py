"""Load the snapshots of annotations for the change log."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot
from lightly_studio.models.sample import SampleTable
from lightly_studio.utils import batching


def load_annotation_snapshots(
    session: Session, annotation_ids: Sequence[UUID]
) -> dict[UUID, AnnotationSnapshot]:
    """Loads the current state of annotations from the database.

    The function reads the flushed state, also of rows that are already in the session.

    Args:
        session: Database session.
        annotation_ids: IDs of the annotations. IDs that do not exist are ignored.

    Returns:
        The snapshot of each annotation that exists, by annotation ID.
    """
    snapshots: dict[UUID, AnnotationSnapshot] = {}
    for batch in batching.batched(items=set(annotation_ids)):
        rows = session.exec(
            select(AnnotationBaseTable, SampleTable.collection_id)
            .join(SampleTable, col(SampleTable.sample_id) == col(AnnotationBaseTable.sample_id))
            .where(col(AnnotationBaseTable.sample_id).in_(batch))
            .options(
                selectinload(AnnotationBaseTable.object_detection_details),
                selectinload(AnnotationBaseTable.segmentation_details),
                selectinload(AnnotationBaseTable.polygon_details),
                selectinload(AnnotationBaseTable.cuboid_3d_details),
                selectinload(AnnotationBaseTable.temporal_span_details),
            )
            # Another statement of the session can change a row with no change to its object.
            .execution_options(populate_existing=True)
        ).all()
        for annotation, collection_id in rows:
            snapshots[annotation.sample_id] = AnnotationSnapshot.from_table(
                annotation=annotation, collection_id=collection_id
            )
    return snapshots
