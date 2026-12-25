"""Services for annotations operations."""

from lightly_studio.services.annotations_service.bulk_create_classifications import (
    bulk_create_classifications,
)
from lightly_studio.services.annotations_service.create_annotation import (
    create_annotation,
)
from lightly_studio.services.annotations_service.create_annotations import (
    create_annotations,
)
from lightly_studio.services.annotations_service.delete_annotation import (
    delete_annotation,
)
from lightly_studio.services.annotations_service.delete_annotations import (
    delete_annotations,
)
from lightly_studio.services.annotations_service.delete_existing_annotations import (
    delete_existing_annotations,
)
from lightly_studio.services.annotations_service.get_annotation_by_id import (
    get_annotation_by_id,
)
from lightly_studio.services.annotations_service.update_annotation import (
    update_annotation,
)
from lightly_studio.services.annotations_service.update_annotation_bounding_box import (
    update_annotation_bounding_box,
)
from lightly_studio.services.annotations_service.update_annotation_cuboid_3d import (
    update_annotation_cuboid_3d,
)
from lightly_studio.services.annotations_service.update_annotation_label import (
    update_annotation_label,
)
from lightly_studio.services.annotations_service.update_annotation_object_track import (
    update_annotation_object_track,
)
from lightly_studio.services.annotations_service.update_annotation_polygons import (
    update_annotation_polygons,
)
from lightly_studio.services.annotations_service.update_annotations import (
    update_annotations,
)
from lightly_studio.services.annotations_service.update_segmentation_mask import (
    update_segmentation_mask,
)
from lightly_studio.services.annotations_service.update_temporal_span import (
    update_temporal_span,
)

__all__ = [
    "bulk_create_classifications",
    "create_annotation",
    "create_annotations",
    "delete_annotation",
    "delete_annotations",
    "delete_existing_annotations",
    "get_annotation_by_id",
    "update_annotation",
    "update_annotation_bounding_box",
    "update_annotation_cuboid_3d",
    "update_annotation_label",
    "update_annotation_object_track",
    "update_annotation_polygons",
    "update_annotations",
    "update_segmentation_mask",
    "update_temporal_span",
]
