"""Functions to add annotations to samples already present in a dataset."""

from __future__ import annotations

import logging
import posixpath
from collections.abc import Iterable, Mapping
from pathlib import Path
from uuid import UUID

import yaml
from labelformat.model.instance_segmentation import (
    ImageInstanceSegmentation,
    InstanceSegmentationInput,
)
from labelformat.model.object_detection import (
    ImageObjectDetection,
    ObjectDetectionInput,
)
from labelformat.utils import ImageDimensionError
from tqdm import tqdm

from lightly_studio.core import labelformat_helpers, path_utils
from lightly_studio.models.annotation.annotation_base import AnnotationCreate
from lightly_studio.transport import active_transport
from lightly_studio.type_definitions import PathLike

logger = logging.getLogger(__name__)

# Constants
SAMPLE_BATCH_SIZE = 32  # Number of samples to process in a single batch
ALLOWED_YOLO_SPLITS = {"train", "val", "test", "minival"}


def skip_and_warn_unreadable_image(path: Path, error: Exception) -> None:
    """``on_error`` hook for annotation ingest: log and skip an unreadable image.

    Args:
        path: The path of the unreadable image.
        error: The error raised while reading the image.
    """
    if not isinstance(error, ImageDimensionError):
        raise error
    logger.warning(f"Skipping annotation for unreadable image '{path}': {error}")


def add_annotations_from_labelformat(  # noqa: PLR0913
    root_collection_id: UUID,
    input_labels: ObjectDetectionInput | InstanceSegmentationInput,
    images_root: PathLike,
    collection_name: str | None = None,
    restrict_to_sample_ids: set[UUID] | None = None,
    stop_after_paths: set[str] | None = None,
) -> list[str]:
    """Add annotations from a labelformat input to images already in a collection.

    This function processes annotations for images that are already present in the database,
    identified by matching their relative paths. It is useful for adding multiple annotation
    collections to the same set of images.

    Args:
        root_collection_id: The ID of the root collection containing the images.
        input_labels: The labelformat input containing images and annotations.
        images_root: The root path used to construct file_path_abs values for matching.
        collection_name: Optional name for the annotation collection. If None, a default name
            is used. Reusing the same name will append to existing annotations in that collection.
        restrict_to_sample_ids: When provided, only annotate images whose resolved sample ID
            is in this set. Used internally to restrict to newly-created images in the
            combined image+annotation path.
        stop_after_paths: When provided, stop reading labels after the images with these
            file_path_abs values are read. By default, all labels are read.

    Returns:
        A list of file_path_abs values from input_labels that had no matching sample in
        the collection. An empty list means all images were found.
    """
    images_root_abs = path_utils.normalize_path_root(images_root)

    # Some formats (e.g. YOLO) open every image during the get_labels() scan. Set a skip+log hook so
    # a broken image is skipped instead of aborting the ingest.
    if getattr(input_labels, "on_error", "unsupported") is None:
        input_labels.on_error = skip_and_warn_unreadable_image  # type: ignore[union-attr]

    label_map = labelformat_helpers.create_label_map(
        root_collection_id=root_collection_id,
        input_labels=input_labels,
    )

    path_to_anno_data: dict[str, ImageInstanceSegmentation | ImageObjectDetection] = {}
    missing_paths: list[str] = []
    skipped_polygons = 0

    # TODO(Michal, 12/2026): Do not leave partial data after an error, see STU-247.
    # Batches are saved while the labels are read. An error leaves the earlier batches saved, and
    # a retry adds them again. We accept this for now: it is expensive to read the labels twice for
    # cloud data, and it can take gigabytes to read them all into memory.
    labels: Iterable[ImageInstanceSegmentation | ImageObjectDetection] = input_labels.get_labels()
    if stop_after_paths is not None:
        labels = _read_labels_until_paths_seen(
            labels=labels, images_root_abs=images_root_abs, paths=stop_after_paths
        )
    for annotation_data in tqdm(labels, desc="Processing annotations", unit=" images"):
        file_path_abs = posixpath.join(images_root_abs, str(annotation_data.image.filename))
        path_to_anno_data[file_path_abs] = annotation_data

        if len(path_to_anno_data) >= SAMPLE_BATCH_SIZE:
            batch_missing_paths, batch_skipped_polygons = _process_annotation_batch(
                root_collection_id=root_collection_id,
                path_to_anno_data=path_to_anno_data,
                label_map=label_map,
                collection_name=collection_name,
                restrict_to_sample_ids=restrict_to_sample_ids,
            )
            missing_paths += batch_missing_paths
            skipped_polygons += batch_skipped_polygons
            path_to_anno_data.clear()

    if path_to_anno_data:
        batch_missing_paths, batch_skipped_polygons = _process_annotation_batch(
            root_collection_id=root_collection_id,
            path_to_anno_data=path_to_anno_data,
            label_map=label_map,
            collection_name=collection_name,
            restrict_to_sample_ids=restrict_to_sample_ids,
        )
        missing_paths += batch_missing_paths
        skipped_polygons += batch_skipped_polygons

    labelformat_helpers.warn_skipped_polygons(count=skipped_polygons)
    return missing_paths


def resolve_yolo_splits(data_yaml: Path, input_split: str | None) -> list[str]:
    """Determine which YOLO splits to process for the given config."""
    if input_split is not None:
        if input_split not in ALLOWED_YOLO_SPLITS:
            raise ValueError(
                f"Split '{input_split}' not found in config file '{data_yaml}'. "
                f"Allowed splits: {sorted(ALLOWED_YOLO_SPLITS)}"
            )
        return [input_split]

    with data_yaml.open() as f:
        config = yaml.safe_load(f)

    config_keys = config.keys() if isinstance(config, dict) else []
    splits = [key for key in config_keys if key in ALLOWED_YOLO_SPLITS]
    if not splits:
        raise ValueError(f"No splits found in config file '{data_yaml}'")
    return splits


def _read_labels_until_paths_seen(
    labels: Iterable[ImageInstanceSegmentation | ImageObjectDetection],
    images_root_abs: str,
    paths: set[str],
) -> Iterable[ImageInstanceSegmentation | ImageObjectDetection]:
    """Yield labels until each of the paths is seen.

    An input can return its labels in a different order each time, so a count is not sufficient.
    """
    unseen_paths = set(paths)
    for label in labels:
        yield label
        unseen_paths.discard(posixpath.join(images_root_abs, str(label.image.filename)))
        if not unseen_paths:
            return


def _process_annotation_batch(
    root_collection_id: UUID,
    path_to_anno_data: Mapping[str, ImageInstanceSegmentation | ImageObjectDetection],
    label_map: dict[int, UUID],
    collection_name: str | None,
    restrict_to_sample_ids: set[UUID] | None,
) -> tuple[list[str], int]:
    """Process annotations for a batch of images.

    Args:
        root_collection_id: The ID of the root collection.
        path_to_anno_data: Mapping from file path to annotation data.
        label_map: Mapping from labelformat category ID to annotation label UUID.
        collection_name: Optional name for the annotation collection.
        restrict_to_sample_ids: If provided, only process samples in this set.

    Returns:
        Paths with no matching sample in the collection, and the number of polygon annotations
        skipped because they have no valid part.
    """
    if not path_to_anno_data:
        return [], 0

    transport = active_transport.get_transport()
    path_to_sample_id = transport.samples.get_image_ids_by_paths(
        collection_id=root_collection_id, file_paths=list(path_to_anno_data.keys())
    )
    matched_sample_ids: set[UUID] = set()
    annotations_to_create: list[AnnotationCreate] = []
    missing_paths: list[str] = []
    skipped_polygons = 0

    for sample_path, anno_data in path_to_anno_data.items():
        sample_id = path_to_sample_id.get(sample_path)
        if sample_id is None:
            missing_paths.append(sample_path)
            continue

        if restrict_to_sample_ids is not None and sample_id not in restrict_to_sample_ids:
            continue

        matched_sample_ids.add(sample_id)
        if isinstance(anno_data, ImageInstanceSegmentation):
            instance_segmentations = [
                labelformat_helpers.get_instance_segmentation_annotation_create(
                    parent_sample_id=sample_id,
                    annotation_label_id=label_map[obj.category.id],
                    segmentation=obj.segmentation,
                    confidence=obj.confidence,
                )
                for obj in anno_data.objects
            ]
            valid_segmentations = [a for a in instance_segmentations if a is not None]
            skipped_polygons += len(instance_segmentations) - len(valid_segmentations)
            annotations_to_create += valid_segmentations
        else:
            annotations_to_create += [
                labelformat_helpers.get_object_detection_annotation_create(
                    parent_sample_id=sample_id,
                    annotation_label_id=label_map[obj.category.id],
                    box=obj.box,
                    confidence=obj.confidence,
                )
                for obj in anno_data.objects
            ]

    if matched_sample_ids:
        transport.annotations.create(
            parent_collection_id=root_collection_id,
            annotations=annotations_to_create,
            collection_name=collection_name,
            covered_sample_ids=list(matched_sample_ids),
        )

    return missing_paths, skipped_polygons
