"""Helper for updating an annotation field in DuckDB.

DuckDB performs over-eager foreign key checks, which can reject direct UPDATEs on
`annotation_base` when other tables hold FK references to it. We therefore use a
delete-and-reinsert pattern when changing the field association.
See https://duckdb.org/docs/stable/sql/indexes.html#over-eager-constraint-checking-in-foreign-keys

DuckDB has no "looking ahead" functionality for referenced tables and neither does it support
cascading updates. Herefore we need to delete and re-insert the affected rows.
See https://duckdb.org/docs/stable/sql/statements/create_table.html.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from uuid import UUID

from sqlmodel import Session, SQLModel, col, select

from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationType,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable, Cuboid3DCreate
from lightly_studio.models.annotation.object_detection import ObjectDetectionAnnotationTable
from lightly_studio.models.annotation.object_track import ObjectTrackTable
from lightly_studio.models.annotation.polygon import PolygonAnnotationTable
from lightly_studio.models.annotation.segmentation import SegmentationAnnotationTable
from lightly_studio.models.temporal_span import TemporalSpanTable
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.utils import batching


def update_annotation_object(
    session: Session,
    annotation: AnnotationBaseTable,
    fields_to_update: dict[str, object] | None,
    cuboid_3d: Cuboid3DCreate | None = None,
    commit: bool = True,
) -> AnnotationBaseTable:
    """Update an annotation's field using delete-and-reinsert.

    Args:
        session: Database session for executing the operation.
        annotation: The annotation to update.
        fields_to_update: Dictionary of field names and values to update.
        cuboid_3d: New cuboid geometry to use when reinserting the cuboid row.
            If None, the existing cuboid geometry is preserved.
        commit: Whether to commit or leave changes in the caller's transaction.

    Returns:
        A copy of the annotation with the updated fields.
    """
    session.refresh(annotation)
    annotation_copy = annotation.model_copy(update=fields_to_update)
    detail_rows = _copy_detail_rows(annotation=annotation_copy, cuboid_3d=cuboid_3d)

    annotation_resolver.delete_annotation(session, annotation.sample_id, delete_sample=False)

    return _reinsert(
        session=session,
        annotation_copies=[annotation_copy],
        detail_rows=detail_rows,
        commit=commit,
    )[0]


def update_annotation_objects(
    session: Session,
    annotations: Sequence[AnnotationBaseTable],
    fields_to_update: dict[str, object],
    commit: bool = True,
) -> list[AnnotationBaseTable]:
    """Update the same fields of many annotations with one delete-and-reinsert.

    The caller must load the annotations with their current values and detail rows.
    The function does not refresh them, because one refresh for each annotation is slow.

    Args:
        session: Database session for executing the operation.
        annotations: The annotations to update.
        fields_to_update: Dictionary of field names and values to update.
        commit: Whether to commit or leave changes in the caller's transaction.

    Returns:
        Copies of the annotations with the updated fields.
    """
    if not annotations:
        return []
    annotation_copies = [
        annotation.model_copy(update=fields_to_update) for annotation in annotations
    ]
    detail_rows = [
        row
        for annotation_copy in annotation_copies
        for row in _copy_detail_rows(annotation=annotation_copy, cuboid_3d=None)
    ]
    deleted_rows = [row for annotation in annotations for row in _loaded_rows(annotation)]

    annotation_resolver.delete_annotations_by_ids(
        session=session,
        annotation_ids=[annotation.sample_id for annotation in annotations],
        delete_samples=False,
    )
    # The reinserted rows have the same keys as the deleted rows. If the deleted rows stay
    # in the session, the flush loads each one again to check for a key conflict.
    for row in deleted_rows:
        if row in session:
            session.expunge(row)

    return _reinsert(
        session=session,
        annotation_copies=annotation_copies,
        detail_rows=detail_rows,
        commit=commit,
    )


def _copy_detail_rows(
    annotation: AnnotationBaseTable, cuboid_3d: Cuboid3DCreate | None
) -> list[SQLModel]:
    """Copy the detail rows of an annotation into new rows for the reinsert."""
    annotation_type = annotation.annotation_type
    detail_rows: list[SQLModel] = []

    # Read only the details of the annotation type, so other types do not run a lazy SELECT.
    seg_details = (
        annotation.segmentation_details
        if annotation_type == AnnotationType.SEGMENTATION_MASK
        else None
    )
    if seg_details:
        detail_rows.append(
            SegmentationAnnotationTable(
                sample_id=annotation.sample_id,
                segmentation_mask=seg_details.segmentation_mask,
                x=seg_details.x,
                y=seg_details.y,
                width=seg_details.width,
                height=seg_details.height,
            )
        )

    polygon_details = (
        annotation.polygon_details if annotation_type == AnnotationType.POLYGON else None
    )
    if polygon_details:
        detail_rows.append(
            PolygonAnnotationTable(
                sample_id=annotation.sample_id,
                polygons=polygon_details.polygons,
                x=polygon_details.x,
                y=polygon_details.y,
                width=polygon_details.width,
                height=polygon_details.height,
            )
        )

    od_details = (
        annotation.object_detection_details
        if annotation_type == AnnotationType.OBJECT_DETECTION
        else None
    )
    if od_details:
        detail_rows.append(
            ObjectDetectionAnnotationTable(
                sample_id=annotation.sample_id,
                x=od_details.x,
                y=od_details.y,
                width=od_details.width,
                height=od_details.height,
            )
        )

    cuboid_details = (
        annotation.cuboid_3d_details if annotation_type == AnnotationType.CUBOID_3D else None
    )
    if cuboid_details:
        source = cuboid_3d if cuboid_3d is not None else cuboid_details
        detail_rows.append(
            Cuboid3DAnnotationTable(
                sample_id=annotation.sample_id,
                frame_id=source.frame_id,
                px=source.px,
                py=source.py,
                pz=source.pz,
                qx=source.qx,
                qy=source.qy,
                qz=source.qz,
                qw=source.qw,
                sx=source.sx,
                sy=source.sy,
                sz=source.sz,
                interpolated=source.interpolated,
            )
        )

    temporal_span_row = annotation.temporal_span_details
    if temporal_span_row:
        detail_rows.append(
            TemporalSpanTable(
                sample_id=annotation.sample_id,
                start_time_s=temporal_span_row.start_time_s,
                end_time_s=temporal_span_row.end_time_s,
                start_time_ns=temporal_span_row.start_time_ns,
                end_time_ns=temporal_span_row.end_time_ns,
            )
        )

    return detail_rows


def _loaded_rows(annotation: AnnotationBaseTable) -> list[SQLModel]:
    """Return the annotation and its detail rows that are loaded in the session."""
    detail_rows = [
        annotation.object_detection_details,
        annotation.segmentation_details,
        annotation.cuboid_3d_details,
        annotation.polygon_details,
        annotation.temporal_span_details,
    ]
    return [annotation, *(row for row in detail_rows if row is not None)]


def _reinsert(
    session: Session,
    annotation_copies: Sequence[AnnotationBaseTable],
    detail_rows: Sequence[SQLModel],
    commit: bool,
) -> list[AnnotationBaseTable]:
    """Insert the annotation copies and their detail rows."""
    # The delete commits internally (DuckDB FK workaround), so the original annotations
    # are already gone. A concurrent deletion of the target track would cause an FK
    # violation on commit and lose the annotations. Fall back to no track assignment.
    existing_track_ids = _get_existing_object_track_ids(
        session=session,
        object_track_ids={
            annotation_copy.object_track_id
            for annotation_copy in annotation_copies
            if annotation_copy.object_track_id is not None
        },
    )
    new_annotations = [
        AnnotationBaseTable(
            sample_id=annotation_copy.sample_id,
            annotation_label_id=annotation_copy.annotation_label_id,
            annotation_type=annotation_copy.annotation_type,
            confidence=annotation_copy.confidence,
            created_at=annotation_copy.created_at,
            parent_sample_id=annotation_copy.parent_sample_id,
            object_track_id=(
                annotation_copy.object_track_id
                if annotation_copy.object_track_id in existing_track_ids
                else None
            ),
        )
        for annotation_copy in annotation_copies
    ]
    session.add_all(new_annotations)
    session.add_all(detail_rows)

    if commit:
        session.commit()
    else:
        session.flush()

    return new_annotations


def _get_existing_object_track_ids(session: Session, object_track_ids: Iterable[UUID]) -> set[UUID]:
    existing_track_ids: set[UUID] = set()
    for batch in batching.batched(items=object_track_ids):
        existing_track_ids.update(
            session.exec(
                select(ObjectTrackTable.object_track_id).where(
                    col(ObjectTrackTable.object_track_id).in_(batch)
                )
            ).all()
        )
    return existing_track_ids
