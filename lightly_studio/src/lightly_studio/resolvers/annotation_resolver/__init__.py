"""Resolvers for database operations."""

from lightly_studio.resolvers.annotation_resolver.bulk_create_classifications import (
    BulkCreateClassificationsResult,
    bulk_create_classifications,
)
from lightly_studio.resolvers.annotation_resolver.create_many import create_many
from lightly_studio.resolvers.annotation_resolver.delete_annotation import (
    delete_annotation,
)
from lightly_studio.resolvers.annotation_resolver.delete_annotations_by_ids import (
    delete_annotations_by_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_adjacent_annotations import (
    get_adjacent_annotations,
)
from lightly_studio.resolvers.annotation_resolver.get_all import get_all
from lightly_studio.resolvers.annotation_resolver.get_all_by_collection_id_and_parent_sample_ids import (  # noqa: E501
    get_all_by_collection_id_and_parent_sample_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_all_by_collection_name import (
    get_all_by_collection_name,
)
from lightly_studio.resolvers.annotation_resolver.get_all_by_object_track_id import (
    get_all_by_object_track_id,
)
from lightly_studio.resolvers.annotation_resolver.get_all_by_parent_sample_ids import (
    get_all_by_parent_sample_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_all_by_parent_sample_ids_and_annotation_collection_id import (  # noqa: E501
    get_all_by_parent_sample_ids_and_annotation_collection_id,
)
from lightly_studio.resolvers.annotation_resolver.get_all_with_payload import (
    AnnotationOrdering,
    get_all_with_payload,
)
from lightly_studio.resolvers.annotation_resolver.get_annotation_crops import (
    AnnotationCrop,
    get_annotation_crops_for_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_by_id import get_by_id, get_by_ids
from lightly_studio.resolvers.annotation_resolver.get_by_id_with_payload import (
    get_by_id_with_payload,
)
from lightly_studio.resolvers.annotation_resolver.get_cuboid_frame_ids_by_sequence_ids import (
    get_cuboid_frame_ids_by_sequence_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_existing_ids import get_existing_ids
from lightly_studio.resolvers.annotation_resolver.get_ids_by_label_ids import get_ids_by_label_ids
from lightly_studio.resolvers.annotation_resolver.get_ids_by_object_track_ids import (
    get_ids_by_object_track_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_label_ids_by_sample_ids import (
    get_label_ids_by_sample_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_manual_cuboid_seq_numbers import (
    get_manual_cuboid_seq_numbers,
)
from lightly_studio.resolvers.annotation_resolver.get_parent_sample_ids import (
    get_parent_sample_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_parent_sample_ids_by_object_track_id import (
    get_parent_sample_ids_by_object_track_id,
)
from lightly_studio.resolvers.annotation_resolver.get_parent_sample_ids_by_object_track_ids import (
    get_parent_sample_ids_by_object_track_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_parent_sample_ids_with_object_tracks import (
    get_parent_sample_ids_with_object_tracks,
)
from lightly_studio.resolvers.annotation_resolver.get_sample_ids import (
    build_sample_ids_query,
    get_sample_ids,
)
from lightly_studio.resolvers.annotation_resolver.get_track_cuboids_in_sequence import (
    get_track_cuboids_in_sequence,
)
from lightly_studio.resolvers.annotation_resolver.get_unembedded_annotation_ids import (
    get_unembedded_annotation_ids,
)
from lightly_studio.resolvers.annotation_resolver.lock_by_object_track_id import (
    lock_by_object_track_id,
)
from lightly_studio.resolvers.annotation_resolver.update_annotation_label import (
    update_annotation_label,
)
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import (
    update_bounding_box,
)
from lightly_studio.resolvers.annotation_resolver.update_cuboid_3d import (
    update_cuboid_3d,
)
from lightly_studio.resolvers.annotation_resolver.update_label_by_object_track_id import (
    update_label_by_object_track_id,
)
from lightly_studio.resolvers.annotation_resolver.update_polygons import (
    update_polygons,
)
from lightly_studio.resolvers.annotation_resolver.update_segmentation_mask import (
    update_segmentation_mask,
)
from lightly_studio.resolvers.annotation_resolver.update_temporal_span import (
    update_temporal_span,
)
from lightly_studio.resolvers.annotation_resolver.update_temporal_span_ns import (
    update_temporal_span_ns,
)

__all__ = [
    "AnnotationCrop",
    "AnnotationOrdering",
    "BulkCreateClassificationsResult",
    "build_sample_ids_query",
    "bulk_create_classifications",
    "create_many",
    "delete_annotation",
    "delete_annotations_by_ids",
    "get_adjacent_annotations",
    "get_all",
    "get_all_by_collection_id_and_parent_sample_ids",
    "get_all_by_collection_name",
    "get_all_by_object_track_id",
    "get_all_by_parent_sample_ids",
    "get_all_by_parent_sample_ids_and_annotation_collection_id",
    "get_all_with_payload",
    "get_annotation_crops_for_ids",
    "get_by_id",
    "get_by_id_with_payload",
    "get_by_ids",
    "get_cuboid_frame_ids_by_sequence_ids",
    "get_existing_ids",
    "get_ids_by_label_ids",
    "get_ids_by_object_track_ids",
    "get_label_ids_by_sample_ids",
    "get_manual_cuboid_seq_numbers",
    "get_parent_sample_ids",
    "get_parent_sample_ids_by_object_track_id",
    "get_parent_sample_ids_by_object_track_ids",
    "get_parent_sample_ids_with_object_tracks",
    "get_sample_ids",
    "get_track_cuboids_in_sequence",
    "get_unembedded_annotation_ids",
    "lock_by_object_track_id",
    "update_annotation_label",
    "update_bounding_box",
    "update_cuboid_3d",
    "update_label_by_object_track_id",
    "update_polygons",
    "update_segmentation_mask",
    "update_temporal_span",
    "update_temporal_span_ns",
]
