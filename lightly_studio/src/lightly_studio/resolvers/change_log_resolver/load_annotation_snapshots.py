"""Load the snapshots of annotations for the change log."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.change_log_snapshot import AnnotationSnapshot
from lightly_studio.models.sample import SampleTable, SampleTagLinkTable
from lightly_studio.utils import batching

_BATCH_SIZE = batching.DEFAULT_BATCH_SIZE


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
    for batch in batching.batched(items=set(annotation_ids), batch_size=_BATCH_SIZE):
        annotations = session.exec(
            select(AnnotationBaseTable)
            .where(col(AnnotationBaseTable.sample_id).in_(batch))
            .options(
                selectinload(AnnotationBaseTable.object_detection_details),
                selectinload(AnnotationBaseTable.segmentation_details),
                selectinload(AnnotationBaseTable.polygon_details),
                selectinload(AnnotationBaseTable.cuboid_3d_details),
            )
            .execution_options(populate_existing=True)
        ).all()
        collection_ids = _get_collection_ids(session=session, sample_ids=batch)
        tag_ids = _get_tag_ids(session=session, sample_ids=batch)
        for annotation in annotations:
            snapshots[annotation.sample_id] = AnnotationSnapshot.from_table(
                annotation=annotation,
                collection_id=collection_ids[annotation.sample_id],
                tag_ids=tag_ids.get(annotation.sample_id, []),
            )
    return snapshots


def _get_collection_ids(session: Session, sample_ids: Sequence[UUID]) -> dict[UUID, UUID]:
    rows = session.exec(
        select(SampleTable.sample_id, SampleTable.collection_id).where(
            col(SampleTable.sample_id).in_(sample_ids)
        )
    ).all()
    return dict(rows)


def _get_tag_ids(session: Session, sample_ids: Sequence[UUID]) -> dict[UUID, list[UUID]]:
    rows = session.exec(
        select(SampleTagLinkTable.sample_id, SampleTagLinkTable.tag_id)
        .where(col(SampleTagLinkTable.sample_id).in_(sample_ids))
        .order_by(col(SampleTagLinkTable.tag_id))
    ).all()
    tag_ids: dict[UUID, list[UUID]] = {}
    for sample_id, tag_id in rows:
        if sample_id is not None and tag_id is not None:
            tag_ids.setdefault(sample_id, []).append(tag_id)
    return tag_ids
