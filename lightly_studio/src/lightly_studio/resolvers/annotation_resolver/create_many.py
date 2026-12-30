"""Handler for database operations related to annotations."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.annotation import polygon
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
    AnnotationWithAttributeValuesCreate,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DAnnotationTable
from lightly_studio.models.annotation.object_detection import (
    ObjectDetectionAnnotationTable,
)
from lightly_studio.models.annotation.polygon import PolygonAnnotationTable
from lightly_studio.models.annotation.segmentation import (
    SegmentationAnnotationTable,
)
from lightly_studio.models.attribute import AttributeValueTable
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_sequence import McapGroupSequenceTable
from lightly_studio.models.sample import SampleCreate
from lightly_studio.models.temporal_span import MAX_TIME_NS, TemporalSpanTable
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
    segmentation, polygon, or cuboid) and attribute values in the annotation collection child
    of the provided parent collection. All rows of the annotations are stored in one commit.

    Callers must supply parent samples from the specified collection. Annotations with a
    temporal span are checked against their parent samples before insertion.

    Attribute values are stored only for an `AnnotationWithAttributeValuesCreate`. This function
    does not validate them: callers must first call `attribute_service.validate_values`. Values
    that are already stored in the same dataset do not need this validation.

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
    polygon_annotations = []
    cuboid_annotations = []
    temporal_spans = []
    attribute_values: list[AttributeValueTable] = []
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

        elif annotation_type == AnnotationType.POLYGON:
            db_polygon = _polygon_details(annotation=annotation_create)
            db_polygon.sample_id = base_annotations[i].sample_id
            polygon_annotations.append(db_polygon)

        elif annotation_type == AnnotationType.CUBOID_3D:
            cuboid = _cuboid_details(annotation=annotation_create)
            cuboid.sample_id = base_annotations[i].sample_id
            cuboid_annotations.append(cuboid)

        temporal_span = _validate_optional_temporal_span(
            annotation=annotation_create, annotation_type=annotation_type
        )
        if temporal_span is not None:
            temporal_span.sample_id = base_annotations[i].sample_id
            temporal_spans.append(temporal_span)

        if isinstance(annotation_create, AnnotationWithAttributeValuesCreate):
            attribute_values.extend(
                AttributeValueTable(
                    sample_id=base_annotations[i].sample_id,
                    attribute_id=value.attribute_id,
                    attribute_option_id=value.attribute_option_id,
                )
                for value in annotation_create.attribute_values
            )

    # Bulk save object detection annotations
    session.bulk_save_objects(object_detection_annotations)
    session.bulk_save_objects(segmentation_annotations)
    session.bulk_save_objects(polygon_annotations)
    session.bulk_save_objects(cuboid_annotations)
    session.bulk_save_objects(temporal_spans)
    session.bulk_save_objects(attribute_values)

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
    seconds_parent_ids = {a.parent_sample_id for a in annotations if _has_seconds_span(a)}
    ns_parent_ids = {a.parent_sample_id for a in annotations if _has_ns_span(a)}
    parent_ids = seconds_parent_ids | ns_parent_ids
    if not parent_ids:
        return
    parents = sample_resolver.get_many_by_id(session=session, sample_ids=list(parent_ids))
    parents_in_collection = [p for p in parents if p.collection_id == parent_collection_id]
    video_parent_ids = {
        p.sample_id for p in parents_in_collection if p.collection.sample_type == SampleType.VIDEO
    }
    sequence_parent_ids = {
        p.sample_id
        for p in parents_in_collection
        if p.collection.sample_type == SampleType.SEQUENCE
    }
    mcap_sequence_parent_ids: set[UUID] = set()
    if sequence_parent_ids:
        query = select(McapGroupSequenceTable.sample_id).where(
            col(McapGroupSequenceTable.sample_id).in_(sequence_parent_ids)
        )
        mcap_sequence_parent_ids = set(session.exec(query).all())
    # A video parent takes only seconds. An MCAP sequence parent takes only nanoseconds.
    if not (seconds_parent_ids <= video_parent_ids and ns_parent_ids <= mcap_sequence_parent_ids):
        raise ValueError(
            "Temporal annotations require a video or MCAP sequence parent in the specified "
            "collection."
        )


def _has_seconds_span(annotation: AnnotationCreate) -> bool:
    return annotation.start_time_s is not None or annotation.end_time_s is not None


def _has_ns_span(annotation: AnnotationCreate) -> bool:
    return annotation.start_time_ns is not None or annotation.end_time_ns is not None


def _validate_optional_temporal_span(
    annotation: AnnotationCreate, annotation_type: AnnotationType
) -> TemporalSpanTable | None:
    """Return the temporal span row without its sample ID, or None if there is no span."""
    if not _has_seconds_span(annotation) and not _has_ns_span(annotation):
        return None

    if annotation_type != AnnotationType.CLASSIFICATION:
        raise ValueError("Temporal spans are only supported for CLASSIFICATION annotations.")

    kind = annotation_type.value
    if _has_ns_span(annotation):
        return _validate_ns_span(annotation=annotation, kind=kind)
    return _validate_seconds_span(annotation=annotation, kind=kind)


def _validate_seconds_span(annotation: AnnotationCreate, kind: str) -> TemporalSpanTable:
    start_time_s = annotation.start_time_s
    end_time_s = annotation.end_time_s
    if start_time_s is None or end_time_s is None:
        raise ValueError(f"Missing start_time_s or end_time_s properties for {kind}.")
    if start_time_s < 0:
        raise ValueError(f"start_time_s must be non-negative for {kind}.")
    if start_time_s >= end_time_s:
        raise ValueError(f"start_time_s must be less than end_time_s for {kind}.")

    return TemporalSpanTable(start_time_s=start_time_s, end_time_s=end_time_s)


def _validate_ns_span(annotation: AnnotationCreate, kind: str) -> TemporalSpanTable:
    start_time_ns = annotation.start_time_ns
    end_time_ns = annotation.end_time_ns
    if start_time_ns is None or end_time_ns is None:
        raise ValueError(f"Missing start_time_ns or end_time_ns properties for {kind}.")
    if start_time_ns < 0:
        raise ValueError(f"start_time_ns must be non-negative for {kind}.")
    if end_time_ns > MAX_TIME_NS:
        raise ValueError(f"end_time_ns must be at most {MAX_TIME_NS} for {kind}.")
    if start_time_ns >= end_time_ns:
        raise ValueError(f"start_time_ns must be less than end_time_ns for {kind}.")

    return TemporalSpanTable(start_time_ns=start_time_ns, end_time_ns=end_time_ns)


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
