"""Handler for database operations related to annotations."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation import polygon
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.annotation.lines_3d import Lines3DAnnotationTable
from lightly_studio.models.annotation.object_detection import (
    ObjectDetectionAnnotationTable,
)
from lightly_studio.models.annotation.polygon import PolygonAnnotationTable
from lightly_studio.models.annotation.segmentation import (
    SegmentationAnnotationTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleCreate
from lightly_studio.models.temporal_span import TemporalSpanTable
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    collection_resolver,
    sample_resolver,
)


def create_many(
    session: Session,
    parent_collection_id: UUID,
    annotations: list[AnnotationCreate],
    collection_name: str | None = None,
) -> list[UUID]:
    """Create multiple annotations in bulk with their respective type-specific details.

    Creates base annotations and their associated type-specific details (object detection,
    segmentation, polygon, or cuboid) in the annotation collection child of the provided parent
    collection.

    Callers must supply parent samples from the specified collection. Annotations with a
    temporal span are checked against their parent samples before insertion.

    Args:
        session: SQLAlchemy session for database operations.
        parent_collection_id: UUID of the parent collection.
        annotations: List of annotation objects to create.
        collection_name: Name of the annotation collection these annotations belong to. It could be
        a name of an existing collection. If `None`, a default name is used.

    Returns:
        List of created annotation IDs.
    """
    _validate_temporal_span_parents(
        session=session, parent_collection_id=parent_collection_id, annotations=annotations
    )

    # Step 1: Create all base annotations
    base_annotations = []
    object_detection_annotations = []
    segmentation_annotations = []
    shape_details: list[
        PolygonAnnotationTable | Cuboid3DAnnotationTable | Lines3DAnnotationTable
    ] = []
    temporal_spans = []
    annotation_collection_id = collection_resolver.get_or_create_child_collection(
        session=session,
        collection_id=parent_collection_id,
        sample_type=SampleType.ANNOTATION,
        name=collection_name,
    )

    sample_ids = sample_resolver.create_many(
        session=session,
        samples=[SampleCreate(collection_id=annotation_collection_id) for _ in annotations],
    )
    for annotation_create, sample_id in zip(annotations, sample_ids):
        # Create base annotation
        db_base_annotation = AnnotationBaseTable(
            sample_id=sample_id,
            annotation_label_id=annotation_create.annotation_label_id,
            annotation_type=annotation_create.annotation_type,
            confidence=annotation_create.confidence,
            parent_sample_id=annotation_create.parent_sample_id,
            object_track_id=annotation_create.object_track_id,
        )

        # Set other relationship details to None
        db_base_annotation.segmentation_details = None
        db_base_annotation.polygon_details = None
        db_base_annotation.object_detection_details = None
        db_base_annotation.cuboid_3d_details = None
        db_base_annotation.lines_3d_details = None

        base_annotations.append(db_base_annotation)

    # Bulk save base annotations and flush to get IDs
    session.bulk_save_objects(base_annotations)
    session.flush()

    # Step 2: Create specific annotation details
    for i, annotation_create in enumerate(annotations):
        annotation_type = base_annotations[i].annotation_type
        # Create object detection details
        if annotation_type == AnnotationType.OBJECT_DETECTION:
            x, y, width, height = _validate_bbox(annotation=annotation_create, kind=annotation_type)

            db_object_detection = ObjectDetectionAnnotationTable(
                sample_id=base_annotations[i].sample_id,
                x=x,
                y=y,
                width=width,
                height=height,
            )
            object_detection_annotations.append(db_object_detection)

        # Create segmentation mask details
        elif annotation_type == AnnotationType.SEGMENTATION_MASK:
            x, y, width, height = _validate_bbox(annotation=annotation_create, kind=annotation_type)
            db_segmentation_mask = SegmentationAnnotationTable(
                sample_id=base_annotations[i].sample_id,
                segmentation_mask=annotation_create.segmentation_mask,
                x=x,
                y=y,
                width=width,
                height=height,
            )
            segmentation_annotations.append(db_segmentation_mask)

        elif annotation_type in _SHAPE_DETAILS_BY_TYPE:
            shape = _SHAPE_DETAILS_BY_TYPE[annotation_type](annotation_create)
            shape.sample_id = base_annotations[i].sample_id
            shape_details.append(shape)

        temporal_span = _validate_optional_temporal_span(
            annotation=annotation_create, annotation_type=annotation_type
        )
        if temporal_span is not None:
            start_time_s, end_time_s = temporal_span
            temporal_spans.append(
                TemporalSpanTable(
                    sample_id=base_annotations[i].sample_id,
                    start_time_s=start_time_s,
                    end_time_s=end_time_s,
                )
            )

    # Bulk save object detection annotations
    session.bulk_save_objects(object_detection_annotations)
    session.bulk_save_objects(segmentation_annotations)
    session.bulk_save_objects(shape_details)
    session.bulk_save_objects(temporal_spans)

    # Bulk add annotation collection coverage entries.
    annotation_collection_coverage_resolver.add_many(
        session=session,
        annotation_collection_id=annotation_collection_id,
        parent_sample_ids={a.parent_sample_id for a in annotations},
    )

    # Commit everything
    session.commit()

    return [annotation.sample_id for annotation in base_annotations]


def _validate_bbox(annotation: AnnotationCreate, kind: str) -> tuple[int, int, int, int]:
    if annotation.x is None or annotation.y is None:
        raise ValueError(f"Missing x or y properties for {kind}.")
    if annotation.width is None:
        raise ValueError(f"Missing width property for {kind}.")
    if annotation.height is None:
        raise ValueError(f"Missing height property for {kind}.")

    return (annotation.x, annotation.y, annotation.width, annotation.height)


def _validate_temporal_span_parents(
    session: Session, parent_collection_id: UUID, annotations: list[AnnotationCreate]
) -> None:
    parent_ids = {
        annotation.parent_sample_id
        for annotation in annotations
        if annotation.start_time_s is not None or annotation.end_time_s is not None
    }
    if not parent_ids:
        return
    parents = sample_resolver.get_many_by_id(session=session, sample_ids=list(parent_ids))
    video_parent_ids_in_collection = {
        parent.sample_id
        for parent in parents
        if parent.collection_id == parent_collection_id
        and parent.collection.sample_type == SampleType.VIDEO
    }
    if parent_ids != video_parent_ids_in_collection:
        raise ValueError("Temporal annotations require a video parent in the specified collection.")


def _validate_optional_temporal_span(
    annotation: AnnotationCreate, annotation_type: AnnotationType
) -> tuple[float, float] | None:
    start_time_s = annotation.start_time_s
    end_time_s = annotation.end_time_s
    if start_time_s is None and end_time_s is None:
        return None

    if annotation_type != AnnotationType.CLASSIFICATION:
        raise ValueError(
            "start_time_s and end_time_s are only supported for CLASSIFICATION annotations."
        )

    kind = annotation_type.value
    if start_time_s is None or end_time_s is None:
        raise ValueError(f"Missing start_time_s or end_time_s properties for {kind}.")
    if start_time_s < 0:
        raise ValueError(f"start_time_s must be non-negative for {kind}.")
    if start_time_s >= end_time_s:
        raise ValueError(f"start_time_s must be less than end_time_s for {kind}.")

    return (start_time_s, end_time_s)


def _cuboid_details(annotation: AnnotationCreate) -> Cuboid3DAnnotationTable:
    cuboid = annotation.cuboid_3d
    if cuboid is None:
        raise ValueError("cuboid_3d is required for cuboid_3d annotations.")
    return Cuboid3DAnnotationTable(
        frame_id=cuboid.frame_id,
        px=cuboid.px,
        py=cuboid.py,
        pz=cuboid.pz,
        qx=cuboid.qx,
        qy=cuboid.qy,
        qz=cuboid.qz,
        qw=cuboid.qw,
        sx=cuboid.sx,
        sy=cuboid.sy,
        sz=cuboid.sz,
        interpolated=cuboid.interpolated,
    )


def _lines_details(annotation: AnnotationCreate) -> Lines3DAnnotationTable:
    lines = annotation.lines_3d
    if lines is None:
        raise ValueError("lines_3d is required for lines_3d annotations.")
    return Lines3DAnnotationTable(
        frame_id=lines.frame_id,
        segments=[[list(start), list(end)] for start, end in lines.segments],
    )


def _polygon_details(annotation: AnnotationCreate) -> PolygonAnnotationTable:
    if annotation.polygons is None:
        raise ValueError("Polygon annotations require polygons.")
    validated = polygon.validate_polygons(polygons=annotation.polygons)
    return PolygonAnnotationTable(
        x=validated.x,
        y=validated.y,
        width=validated.width,
        height=validated.height,
        polygons=validated.polygons,
    )


# Builds the details row of each annotation type that has one table of shape details.
_SHAPE_DETAILS_BY_TYPE: dict[
    AnnotationType,
    Callable[
        [AnnotationCreate],
        PolygonAnnotationTable | Cuboid3DAnnotationTable | Lines3DAnnotationTable,
    ],
] = {
    AnnotationType.POLYGON: lambda annotation: _polygon_details(annotation=annotation),
    AnnotationType.CUBOID_3D: lambda annotation: _cuboid_details(annotation=annotation),
    AnnotationType.LINES_3D: lambda annotation: _lines_details(annotation=annotation),
}
