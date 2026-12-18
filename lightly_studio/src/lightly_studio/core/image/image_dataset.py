"""LightlyStudio Image Dataset."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from uuid import UUID

import fsspec
from fsspec.implementations.local import LocalFileSystem
from labelformat.formats import (
    COCOInstanceSegmentationInput,
    COCOObjectDetectionInput,
    LightlyObjectDetectionInput,
    PascalVOCSemanticSegmentationInput,
    YOLOv8InstanceSegmentationInput,
    YOLOv8ObjectDetectionInput,
)
from labelformat.model.instance_segmentation import (
    InstanceSegmentationInput,
)
from labelformat.model.object_detection import (
    ObjectDetectionInput,
)

from lightly_studio.analytics import ingest_tracking
from lightly_studio.analytics.ingest_tracking import IngestFormat
from lightly_studio.core import annotation_file_task, path_utils
from lightly_studio.core.annotation_file_task import AnnotationFileTask
from lightly_studio.core.dataset import BaseSampleDataset
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.image import add_annotations, add_images
from lightly_studio.core.image.add_images import BrokenImageCollector
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.image.transport_image_dataset_evaluate import TransportImageDatasetEvaluate
from lightly_studio.core.transport_dataset_export import TransportImageDatasetExport
from lightly_studio.database import db_manager
from lightly_studio.dataset import fsspec_lister
from lightly_studio.embed import embed_samples
from lightly_studio.export.image_dataset_export import ImageDatasetExport
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.models.validation_report import ValidationReport
from lightly_studio.resolvers import collection_resolver
from lightly_studio.transport import active_transport
from lightly_studio.type_definitions import PathLike
from lightly_studio.validation import run_validation

logger = logging.getLogger(__name__)


class ImageDataset(BaseSampleDataset[ImageSample]):
    """Image dataset.

    It can be created or loaded using one of the static methods:
    ```python
    dataset = ImageDataset.create()
    dataset = ImageDataset.load()
    dataset = ImageDataset.load_or_create()
    ```

    Samples can be added to the dataset using various methods:
    ```python
    dataset.add_images_from_path(...)
    dataset.add_samples_from_yolo(...)
    dataset.add_samples_from_coco(...)
    dataset.add_samples_from_coco_caption(...)
    dataset.add_samples_from_labelformat(...)
    ```

    The dataset samples can be queried directly by iterating over it or slicing it:
    ```python
    dataset = ImageDataset.load("my_dataset")
    first_ten_samples = dataset[:10]
    for sample in dataset:
        print(sample.file_name)
        sample.metadata["new_key"] = "new_value"
    ```

    For filtering or ordering samples first, use the query interface:
    ```python
    from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField

    dataset = ImageDataset.load("my_dataset")
    query = dataset.match(ImageSampleField.width > 10).order_by(ImageSampleField.file_name)
    for sample in query:
        ...
    ```
    """

    @staticmethod
    def sample_type() -> SampleType:
        """Returns the sample type."""
        return SampleType.IMAGE

    @staticmethod
    def sample_class() -> type[ImageSample]:
        """Returns the sample class."""
        return ImageSample

    def export(self, query: DatasetQuery | None = None) -> ImageDatasetExport:
        """Return an ImageDatasetExport instance which can export the dataset in various formats.

        Args:
            query:
                The dataset query to export. If None, the default query `self.query()` is used.
        """
        if query is None:
            query = self.query()
        return TransportImageDatasetExport(dataset_id=self.dataset_id, query=query)

    def add_images_from_path(
        self,
        path: PathLike,
        allowed_extensions: Iterable[str] | None = None,
        embed: bool = True,
        tag_depth: int = 0,
        limit: int | None = None,
    ) -> None:
        """Adding images from the specified path to the dataset.

        Args:
            path: Path to the folder containing the images to add.
            allowed_extensions: An iterable container of allowed image file
                extensions.
            embed: If True, generate embeddings for the newly added images. Existing images
                without an embedding of the default embedding model are also embedded.
            tag_depth: Defines the tagging behavior based on directory depth.
                - `tag_depth=0` (default): No automatic tagging is performed.
                - `tag_depth=N` (N >= 1): Creates a tag for each of the first `N`
                  directory levels below `path`, or fewer if an image is nested
                  less deeply, so an image may receive several tags. Images
                  directly under `path` are not tagged.
            limit: Maximum number of samples to load. By default, all samples are loaded.

        Raises:
            ValueError: If tag_depth is negative, or if limit is not None and not
                greater than 0.
            AllInputFilesFailedError: If every image in the path is missing or broken.
        """
        source = ingest_tracking.get_source(path=path)
        active_transport.get_transport().ingestion.add_images_from_path(
            collection_id=self.collection_id,
            # The server can have another working directory than the client.
            path=path_utils.normalize_path_root(path=path),
            allowed_extensions=None if allowed_extensions is None else list(allowed_extensions),
            embed=embed,
            tag_depth=tag_depth,
            limit=limit,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.IMAGE, ingest_format=IngestFormat.FOLDER
        )

    def add_annotations_from_labelformat(
        self,
        input_labels: ObjectDetectionInput | InstanceSegmentationInput,
        images_root: PathLike,
        annotation_source: str,
        embed_annotations: bool = True,
    ) -> None:
        """Attach annotations from a labelformat input to images already in the dataset.

        Images are matched by relative path under ``images_root``. Annotations are grouped
        under an annotation source identified by ``annotation_source``; reusing the same
        annotation_source appends to that source.

        Args:
            input_labels: Labelformat input object (e.g. ``COCOObjectDetectionInput``).
            images_root: Root path used to construct absolute image paths for matching.
            annotation_source: Name of the annotation source.
            embed_annotations: If True, generate embeddings for the annotation crops.

        Raises:
            NotImplementedError: If `embed_annotations` is True after `ls.connect()`.
        """
        _check_annotation_embedding(embed=embed_annotations)
        missing = add_annotations.add_annotations_from_labelformat(
            root_collection_id=self.collection_id,
            input_labels=input_labels,
            images_root=images_root,
            collection_name=annotation_source,
        )
        _log_missing_images(annotation_source=annotation_source, missing_paths=missing)
        _generate_embeddings_annotations(
            root_collection_id=self.collection_id,
            annotation_collection_name=annotation_source,
            embed=embed_annotations,
        )

    def add_annotations_from_coco(  # noqa: PLR0913
        self,
        annotations_json: PathLike,
        images_root: PathLike,
        annotation_source: str,
        annotation_type: AnnotationType | None = None,
        embed_annotations: bool = True,
        annotation_task: AnnotationFileTask | None = None,
    ) -> None:
        """Attach COCO annotations to images already in the dataset.

        Args:
            annotations_json: Path to the COCO annotations JSON file.
            images_root: Root path used for matching image filenames.
            annotation_source: Name of the annotation source.
            annotation_type: Deprecated. Use `annotation_task` instead.
            embed_annotations: If True, generate embeddings for the annotation crops.
            annotation_task: What to read from the file. `OBJECT_DETECTION` (default) reads
                the boxes. `INSTANCE_SEGMENTATION` reads the polygon and mask segmentations.

        Raises:
            ValueError: If both `annotation_task` and `annotation_type` are set.
            NotImplementedError: If `embed_annotations` is True after `ls.connect()`.
        """
        task = annotation_file_task.resolve_annotation_task(
            annotation_task=annotation_task, annotation_type=annotation_type
        )
        self.add_annotations_from_labelformat(
            input_labels=_create_coco_input(annotations_json=annotations_json, task=task),
            images_root=images_root,
            annotation_source=annotation_source,
            embed_annotations=embed_annotations,
        )

    def add_annotations_from_yolo(
        self,
        data_yaml: PathLike,
        annotation_source: str,
        input_split: str | None = None,
        embed_annotations: bool = True,
        annotation_task: AnnotationFileTask | None = None,
    ) -> None:
        """Attach YOLO annotations to images already in the dataset.

        Args:
            data_yaml: Path to the YOLO ``data.yaml`` file.
            annotation_source: Name of the annotation source.
            input_split: Specific split (e.g. ``"train"``). ``None`` loads all splits.
            embed_annotations: If True, generate embeddings for the annotation crops.
            annotation_task: What to read from the label files. `OBJECT_DETECTION` (default)
                reads boxes. `INSTANCE_SEGMENTATION` reads polygons, one per line.

        Raises:
            NotImplementedError: If `embed_annotations` is True after `ls.connect()`.
        """
        _check_annotation_embedding(embed=embed_annotations)
        task = annotation_file_task.resolve_annotation_task(
            annotation_task=annotation_task, annotation_type=None
        )
        data_yaml = Path(data_yaml).absolute()
        missing: list[str] = []
        for split in add_annotations.resolve_yolo_splits(
            data_yaml=data_yaml, input_split=input_split
        ):
            label_input = _create_yolo_input(data_yaml=data_yaml, split=split, task=task)
            missing += add_annotations.add_annotations_from_labelformat(
                root_collection_id=self.collection_id,
                input_labels=label_input,
                images_root=label_input._images_dir(),  # noqa: SLF001
                collection_name=annotation_source,
            )
        _log_missing_images(annotation_source=annotation_source, missing_paths=missing)
        _generate_embeddings_annotations(
            root_collection_id=self.collection_id,
            annotation_collection_name=annotation_source,
            embed=embed_annotations,
        )

    def add_annotations_from_pascal_voc_segmentations(
        self,
        masks_path: PathLike,
        images_root: PathLike,
        class_id_to_name: Mapping[int, str],
        annotation_source: str,
    ) -> None:
        """Attach Pascal VOC semantic segmentation masks to images already in the dataset.

        Args:
            masks_path: Path to the folder containing the segmentation masks.
            images_root: Root path used for matching image filenames.
            class_id_to_name: Mapping from class IDs to class names.
            annotation_source: Name of the annotation source.
        """
        images_root = _normalize_input_path(path=images_root)
        masks_path = _normalize_input_path(path=masks_path)

        # Pascal VOC opens every image to read its dimensions during the from_dirs folder scan,
        # which happens here at construction (not lazily in get_labels). Skip a broken image with
        # a warning instead of aborting the whole scan: this path only attaches annotations to
        # images already in the dataset, so a broken image simply gets none attached here.
        label_input = PascalVOCSemanticSegmentationInput.from_dirs(
            images_dir=images_root,
            masks_dir=masks_path,
            class_id_to_name=class_id_to_name,
            on_error=add_annotations.skip_and_warn_unreadable_image,
        )
        self.add_annotations_from_labelformat(
            input_labels=label_input,
            images_root=images_root,
            annotation_source=annotation_source,
            embed_annotations=False,
        )

    def delete_annotation_source(self, annotation_source: str) -> int:
        """Delete an annotation source, all its annotations and their captions.

        Delete the evaluation runs that use the annotation source first.

        Args:
            annotation_source: Name of the annotation source.

        Returns:
            The number of deleted annotations.

        Raises:
            ValueError: If the dataset has no annotation source with this name.
            AnnotationSourceInUseError: If evaluation runs or export jobs use the annotation
                source, or if it has child collections other than captions.
        """
        transport = active_transport.get_transport()
        source = transport.collections.get_by_name(
            name=annotation_source, parent_collection_id=self.collection_id
        )
        if source is None or source.sample_type != SampleType.ANNOTATION:
            raise ValueError(f"The dataset has no annotation source '{annotation_source}'.")
        return transport.annotations.delete_annotation_source(
            dataset_collection_id=self.collection_id, annotation_source_id=source.collection_id
        )

    def add_samples_from_labelformat(  # noqa: PLR0913
        self,
        input_labels: ObjectDetectionInput | InstanceSegmentationInput,
        images_path: PathLike,
        split: str | None = None,
        embed: bool = True,
        annotation_source: str | None = None,
        embed_annotations: bool = True,
        limit: int | None = None,
    ) -> None:
        """Load a dataset from a labelformat object and store in database.

        Args:
            input_labels: The labelformat input object.
            images_path: Path to the folder containing the images.
            split: Optional split name to tag samples (e.g., 'train', 'val').
                If provided, all samples will be tagged with this name.
            embed: If True, generate embeddings for the newly added samples. Existing images
                without an embedding of the default embedding model are also embedded.
            annotation_source: Name of the annotation source to add the annotations
                to. Reusing the same source name appends to that source. If `None`,
                a default source is used.
            embed_annotations: If True, generate embeddings for the annotation crops.
            limit: Maximum number of samples to load. By default, all samples are loaded.

        Raises:
            ValueError: If limit is not None and not greater than 0.
            NotImplementedError: If `embed_annotations` is True after `ls.connect()`.
        """
        _check_annotation_embedding(embed=embed_annotations)
        source = ingest_tracking.get_source(path=images_path)
        fsspec_lister.validate_limit(limit)
        images_path = _normalize_input_path(path=images_path)

        loaded = add_images.load_into_dataset_from_labelformat(
            ingestion=active_transport.get_transport().ingestion,
            root_collection_id=self.collection_id,
            input_labels=input_labels,
            images_path=images_path,
            collection_name=annotation_source,
            limit=limit,
        )

        _postprocess_images(
            collection_id=self.collection_id,
            sample_ids=loaded.sample_ids,
            created_sample_ids=loaded.created_sample_ids,
            tag=split,
            embed=embed,
        )
        _generate_embeddings_annotations(
            root_collection_id=self.collection_id,
            annotation_collection_name=annotation_source,
            embed=embed_annotations,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.IMAGE, ingest_format=IngestFormat.LABELFORMAT
        )

    def add_samples_from_yolo(  # noqa: PLR0913
        self,
        data_yaml: PathLike,
        input_split: str | None = None,
        embed: bool = True,
        annotation_source: str | None = None,
        embed_annotations: bool = True,
        limit: int | None = None,
        tag_depth: int = 0,
        annotation_task: AnnotationFileTask | None = None,
    ) -> None:
        """Load a dataset in YOLO format and store in DB.

        Args:
            data_yaml: Path to the YOLO data.yaml file.
            input_split: The split to load (e.g., 'train', 'val', 'test').
                If None, all available splits will be loaded and assigned a corresponding tag.
            embed: If True, generate embeddings for the newly added samples. Existing images
                without an embedding of the default embedding model are also embedded.
            annotation_source: Name of the annotation source to add the annotations
                to. Reusing the same source name appends to that source. If `None`,
                a default source is used.
            embed_annotations: If True, generate embeddings for the annotation crops.
            limit: Maximum number of samples to load, in total across all processed
                splits. By default, all samples are loaded.
            tag_depth: Tags each sample by the directory levels of its image path below the
                split's images directory. `tag_depth=0` (default) skips this; `tag_depth=N`
                creates a tag for each of the first `N` directory levels. These tags are
                added on top of the split tag.
            annotation_task: What to read from the label files. `OBJECT_DETECTION` (default)
                reads boxes. `INSTANCE_SEGMENTATION` reads polygons, one per line.

        Raises:
            ValueError: If tag_depth is negative, or if limit is not None and not greater
                than 0.
            NotImplementedError: If `embed_annotations` is True after `ls.connect()`.
        """
        _check_annotation_embedding(embed=embed_annotations)
        task = annotation_file_task.resolve_annotation_task(
            annotation_task=annotation_task, annotation_type=None
        )
        source = ingest_tracking.get_source(path=data_yaml)
        fsspec_lister.validate_limit(limit)
        if tag_depth < 0:
            raise ValueError(f"tag_depth must be non-negative, got {tag_depth}.")
        data_yaml = Path(data_yaml).absolute()

        if not data_yaml.is_file() or data_yaml.suffix != ".yaml":
            raise FileNotFoundError(f"YOLO data yaml file not found: '{data_yaml}'")

        # Determine which splits to process
        splits_to_process = add_annotations.resolve_yolo_splits(
            data_yaml=data_yaml, input_split=input_split
        )

        all_created_sample_ids = []
        remaining = limit

        # Process each split
        for split in splits_to_process:
            if remaining is not None and remaining <= 0:
                break
            # Load the dataset using labelformat.
            label_input = _create_yolo_input(data_yaml=data_yaml, split=split, task=task)
            images_path = label_input._images_dir()  # noqa: SLF001

            loaded = add_images.load_into_dataset_from_labelformat(
                ingestion=active_transport.get_transport().ingestion,
                root_collection_id=self.collection_id,
                input_labels=label_input,
                images_path=images_path,
                collection_name=annotation_source,
                limit=remaining,
            )

            # Tag samples with split name
            _postprocess_images(
                collection_id=self.collection_id,
                sample_ids=loaded.sample_ids,
                created_sample_ids=[],
                tag=split,
                embed=False,
            )
            # Tag samples by their directory levels below the split's images directory.
            active_transport.get_transport().ingestion.add_directory_tags(
                collection_id=self.collection_id,
                path=str(images_path),
                sample_ids=loaded.sample_ids,
                tag_depth=tag_depth,
            )

            all_created_sample_ids.extend(loaded.created_sample_ids)
            if remaining is not None:
                remaining -= len(loaded.sample_ids)

        # Generate embeddings for all samples at once
        _postprocess_images(
            collection_id=self.collection_id,
            sample_ids=[],
            created_sample_ids=all_created_sample_ids,
            tag=None,
            embed=embed,
        )
        _generate_embeddings_annotations(
            root_collection_id=self.collection_id,
            annotation_collection_name=annotation_source,
            embed=embed_annotations,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.IMAGE, ingest_format=IngestFormat.YOLO
        )

    def add_samples_from_coco(  # noqa: PLR0913
        self,
        annotations_json: PathLike,
        images_path: PathLike,
        annotation_type: AnnotationType | None = None,
        split: str | None = None,
        embed: bool = True,
        annotation_source: str | None = None,
        embed_annotations: bool = True,
        limit: int | None = None,
        tag_depth: int = 0,
        annotation_task: AnnotationFileTask | None = None,
    ) -> None:
        """Load a dataset in COCO format and store in DB.

        Args:
            annotations_json: Path to the COCO annotations JSON file.
            images_path: Path to the folder containing the images.
            annotation_type: Deprecated. Use `annotation_task` instead.
            split: Optional split name to tag samples (e.g., 'train', 'val').
                If provided, all samples will be tagged with this name.
            embed: If True, generate embeddings for the newly added samples. Existing images
                without an embedding of the default embedding model are also embedded.
            annotation_source: Name of the annotation source to add the annotations
                to. Reusing the same source name appends to that source. If `None`,
                a default source is used.
            embed_annotations: If True, generate embeddings for the annotation crops.
            limit: Maximum number of samples to load. By default, all samples are loaded.
            tag_depth: Tags each sample by the directory levels of its image path below
                `images_path`. `tag_depth=0` (default) skips this; `tag_depth=N` creates a
                tag for each of the first `N` directory levels (see `add_images_from_path`).
                These tags are added on top of the `split` tag.
            annotation_task: What to read from the file. `OBJECT_DETECTION` (default) reads
                the boxes. `INSTANCE_SEGMENTATION` reads the polygon and mask segmentations.

        Raises:
            ValueError: If tag_depth is negative, or if limit is not None and not greater
                than 0, or if both `annotation_task` and `annotation_type` are set.
            NotImplementedError: If `embed_annotations` is True after `ls.connect()`.
        """
        _check_annotation_embedding(embed=embed_annotations)
        task = annotation_file_task.resolve_annotation_task(
            annotation_task=annotation_task, annotation_type=annotation_type
        )
        source = ingest_tracking.get_source(path=images_path)
        fsspec_lister.validate_limit(limit)
        if tag_depth < 0:
            raise ValueError(f"tag_depth must be non-negative, got {tag_depth}.")
        images_path = _normalize_input_path(path=images_path)
        fs, fs_path = fsspec.core.url_to_fs(url=annotations_json)
        if not str(annotations_json).endswith(".json") or not _is_file(fs=fs, path=fs_path):
            raise FileNotFoundError(f"COCO annotations json file not found: '{annotations_json}'")

        label_input = _create_coco_input(annotations_json=annotations_json, task=task)

        loaded = add_images.load_into_dataset_from_labelformat(
            ingestion=active_transport.get_transport().ingestion,
            root_collection_id=self.collection_id,
            input_labels=label_input,
            images_path=images_path,
            collection_name=annotation_source,
            limit=limit,
        )

        _postprocess_images(
            collection_id=self.collection_id,
            sample_ids=loaded.sample_ids,
            created_sample_ids=[],
            tag=split,
            embed=False,
        )
        # Tag samples by their directory levels below the images directory.
        active_transport.get_transport().ingestion.add_directory_tags(
            collection_id=self.collection_id,
            path=str(images_path),
            sample_ids=loaded.sample_ids,
            tag_depth=tag_depth,
        )
        _postprocess_images(
            collection_id=self.collection_id,
            sample_ids=[],
            created_sample_ids=loaded.created_sample_ids,
            tag=None,
            embed=embed,
        )
        _generate_embeddings_annotations(
            root_collection_id=self.collection_id,
            annotation_collection_name=annotation_source,
            embed=embed_annotations,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.IMAGE, ingest_format=IngestFormat.COCO
        )

    def add_samples_from_pascal_voc_segmentations(  # noqa: PLR0913
        self,
        images_path: PathLike,
        masks_path: PathLike,
        class_id_to_name: Mapping[int, str],
        split: str | None = None,
        embed: bool = True,
        annotation_source: str | None = None,
        limit: int | None = None,
    ) -> None:
        """Load a Pascal VOC segmentation dataset and store in DB.

        Pascal VOC masks encode class IDs per pixel (semantic segmentation).
        The masks are persisted as `AnnotationType.SEGMENTATION_MASK`.
        Query and export workflows should use segmentation mask type filters.

        Args:
            images_path: Path to the folder containing the images.
            masks_path: Path to the folder containing the masks.
            class_id_to_name: Mapping from class IDs to class names.
            split: Optional split name to tag samples (e.g., 'train', 'val').
                If provided, all samples will be tagged with this name.
            embed: If True, generate embeddings for the newly added samples. Existing images
                without an embedding of the default embedding model are also embedded.
            annotation_source: Name of the annotation source to add the annotations
                to. Reusing the same source name appends to that source. If `None`,
                a default source is used.
            limit: Maximum number of samples to load. By default, all samples are loaded.

        Raises:
            ValueError: If limit is not None and not greater than 0.
        """
        source = ingest_tracking.get_source(path=images_path)
        fsspec_lister.validate_limit(limit)
        images_path = _normalize_input_path(path=images_path)
        masks_path = _normalize_input_path(path=masks_path)

        # Pascal VOC opens every image to read its dimensions during the from_dirs folder scan,
        # which happens here at construction (not lazily in get_images/get_labels). Record broken
        # images through the same collector that load_into_dataset_from_labelformat uses for the
        # lazy formats, so the scan does not abort and the broken images land in its report.
        broken_image_collector = BrokenImageCollector()

        label_input = PascalVOCSemanticSegmentationInput.from_dirs(
            images_dir=images_path,
            masks_dir=masks_path,
            class_id_to_name=class_id_to_name,
            on_error=broken_image_collector,
        )

        loaded = add_images.load_into_dataset_from_labelformat(
            ingestion=active_transport.get_transport().ingestion,
            root_collection_id=self.collection_id,
            input_labels=label_input,
            images_path=images_path,
            collection_name=annotation_source,
            limit=limit,
            broken_image_collector=broken_image_collector,
        )

        _postprocess_images(
            collection_id=self.collection_id,
            sample_ids=loaded.sample_ids,
            created_sample_ids=loaded.created_sample_ids,
            tag=split,
            embed=embed,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.IMAGE, ingest_format=IngestFormat.PASCAL_VOC
        )

    def add_samples_from_lightly(  # noqa: PLR0913
        self,
        input_folder: PathLike,
        images_rel_path: str = "../images",
        split: str | None = None,
        embed: bool = True,
        annotation_source: str | None = None,
        embed_annotations: bool = True,
        limit: int | None = None,
    ) -> None:
        """Load a dataset in Lightly format and store in DB.

        Args:
            input_folder: Path to the folder containing the annotations/predictions.
            images_rel_path: Relative path to images folder from label folder.
            split: Optional split name to tag samples (e.g., 'train', 'val').
                If provided, all samples will be tagged with this name.
            embed: If True, generate embeddings for the newly added samples. Existing images
                without an embedding of the default embedding model are also embedded.
            annotation_source: Name of the annotation source to add the annotations
                to. Reusing the same source name appends to that source. If `None`,
                a default source is used.
            embed_annotations: If True, generate embeddings for the annotation crops.
            limit: Maximum number of samples to load. By default, all samples are loaded.

        Raises:
            ValueError: If limit is not None and not greater than 0.
            NotImplementedError: If `embed_annotations` is True after `ls.connect()`.
        """
        _check_annotation_embedding(embed=embed_annotations)
        source = ingest_tracking.get_source(path=input_folder)
        fsspec_lister.validate_limit(limit)
        input_folder = Path(input_folder).absolute()

        # Load the dataset using labelformat.
        label_input = LightlyObjectDetectionInput(
            input_folder=input_folder, images_rel_path=images_rel_path
        )
        images_path = input_folder / images_rel_path

        loaded = add_images.load_into_dataset_from_labelformat(
            ingestion=active_transport.get_transport().ingestion,
            root_collection_id=self.collection_id,
            input_labels=label_input,
            images_path=images_path,
            collection_name=annotation_source,
            limit=limit,
        )

        _postprocess_images(
            collection_id=self.collection_id,
            sample_ids=loaded.sample_ids,
            created_sample_ids=loaded.created_sample_ids,
            tag=split,
            embed=embed,
        )
        _generate_embeddings_annotations(
            root_collection_id=self.collection_id,
            annotation_collection_name=annotation_source,
            embed=embed_annotations,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.IMAGE, ingest_format=IngestFormat.LIGHTLY
        )

    def add_samples_from_coco_caption(
        self,
        annotations_json: PathLike,
        images_path: PathLike,
        split: str | None = None,
        embed: bool = True,
        limit: int | None = None,
    ) -> None:
        """Load a dataset in COCO caption format and store in DB.

        Args:
            annotations_json: Path to the COCO caption JSON file.
            images_path: Path to the folder containing the images.
            split: Optional split name to tag samples (e.g., 'train', 'val').
                If provided, all samples will be tagged with this name.
            embed: If True, generate embeddings for the newly added samples. Existing images
                without an embedding of the default embedding model are also embedded.
            limit: Maximum number of samples to load. By default, all samples are loaded.

        Raises:
            ValueError: If limit is not None and not greater than 0.
        """
        source = ingest_tracking.get_source(path=images_path)
        fsspec_lister.validate_limit(limit)
        annotations_json = _normalize_input_path(path=annotations_json)
        images_path = _normalize_input_path(path=images_path)
        fs, fs_path = fsspec.core.url_to_fs(url=str(annotations_json))
        if not str(annotations_json).endswith(".json") or not _is_file(fs=fs, path=fs_path):
            raise FileNotFoundError(f"COCO caption json file not found: '{annotations_json}'")

        loaded = add_images.load_into_dataset_from_coco_captions(
            ingestion=active_transport.get_transport().ingestion,
            root_collection_id=self.collection_id,
            annotations_json=annotations_json,
            images_path=images_path,
            limit=limit,
        )

        _postprocess_images(
            collection_id=self.collection_id,
            sample_ids=loaded.sample_ids,
            created_sample_ids=loaded.created_sample_ids,
            tag=split,
            embed=embed,
        )
        ingest_tracking.track_samples_ingested(
            source=source, sample_type=SampleType.IMAGE, ingest_format=IngestFormat.COCO_CAPTION
        )

    def evaluate(self, query: DatasetQuery | None = None) -> TransportImageDatasetEvaluate:
        """Return the evaluation facade for this dataset.

        The returned object exposes the task-specific evaluation methods and the read methods
        of `ImageDatasetEvaluate`, e.g. ``dataset.evaluate().object_detection(...)``.

        Args:
            query:
                The dataset query to evaluate. If None, the default query
                ``self.query()`` is used.
        """
        if query is None:
            query = self.query()
        return TransportImageDatasetEvaluate(collection_id=self.collection_id, query=query)

    # TODO(Szabolcs, 11/2026): Add validate_annotations to video frame datasets.
    def validate_annotations(
        self, annotation_source: str, query: DatasetQuery | None = None
    ) -> ValidationReport:
        """Check the dataset's object-detection annotations for integrity problems.

        Args:
            annotation_source: Name of the annotation source to check.
            query: The dataset query to check. If None, the default query
                ``self.query()`` is used.

        Returns:
            A report of the flagged annotations.

        Raises:
            ValueError: If the annotation source does not exist, if it has annotations other than
                object-detection boxes, or if ``query`` belongs to another dataset.
            UnsupportedQueryError: If the transport is remote and cannot send the query.
        """
        if query is None:
            query = self.query()
        if query.dataset.collection_id != self.collection_id:
            raise ValueError("The query belongs to another dataset.")
        request = query.build_evaluation_request()
        if request is None:
            return run_validation.validate_object_detection(
                session=db_manager.persistent_session(),
                collection_id=self.collection_id,
                annotation_source=annotation_source,
                sample_ids=list(query.iter_sample_ids()),
            )
        return active_transport.get_transport().compute.validate_annotations(
            collection_id=self.collection_id,
            request=request,
            limit=query.slice_limit,
            annotation_source=annotation_source,
        )


def _postprocess_images(
    collection_id: UUID,
    sample_ids: Sequence[UUID],
    created_sample_ids: Sequence[UUID],
    tag: str | None,
    embed: bool,
) -> None:
    """Tag the ingested images and generate embeddings for the created images.

    Args:
        collection_id: The ID of the collection to associate with the embedding model.
        sample_ids: The sample IDs to tag.
        created_sample_ids: The sample IDs to embed.
        embed: If True, generate embeddings for the created samples.
        tag: Optional tag name to assign to the samples.
    """
    transport = active_transport.get_transport()
    if tag is not None and sample_ids:
        transport.tags.add_to_samples(
            collection_id=collection_id, tag_name=tag, sample_ids=sample_ids
        )

    if embed:
        transport.ingestion.embed_images(collection_id=collection_id, sample_ids=created_sample_ids)


def _normalize_input_path(path: PathLike) -> PathLike:
    """Return absolute path for local inputs and preserve remote URIs."""
    fs, _ = fsspec.core.url_to_fs(url=str(path))
    if isinstance(fs, LocalFileSystem):
        return Path(path).absolute()
    return str(path)


def _check_annotation_embedding(embed: bool) -> None:
    # Check before the import, so that a remote import does not stop after the annotations.
    if embed and active_transport.is_remote():
        raise NotImplementedError(
            "Annotation embeddings are not supported with a remote connection yet. "
            "Pass embed_annotations=False."
        )


def _generate_embeddings_annotations(
    root_collection_id: UUID,
    annotation_collection_name: str | None,
    embed: bool,
) -> None:
    """Generate and store embeddings for annotation crops.

    Object-detection and segmentation-mask annotations are both embedded.

    Args:
        root_collection_id: The ID of the root collection whose annotation child
            collection should receive embeddings.
        annotation_collection_name: Name of the annotation child collection. If None,
            the default annotation collection name is used.
        embed: If False, this is a no-op.
    """
    if not embed:
        return
    session = db_manager.persistent_session()
    # Get annotation collection if it exists. Otherwise skip embedding generation.
    child_collection_name = annotation_collection_name or SampleType.ANNOTATION.value.lower()
    annotation_collection_id = collection_resolver.get_by_name(
        session=session,
        name=child_collection_name,
        parent_collection_id=root_collection_id,
    )
    if annotation_collection_id is None:
        return
    embed_samples.embed_annotation_collection(
        session=session, annotation_collection_id=annotation_collection_id
    )


def _is_file(fs: fsspec.AbstractFileSystem, path: str) -> bool:
    """Return True if the path is a file, False if it is missing or not a file."""
    try:
        return bool(fs.info(path)["type"] == "file")
    # `NotADirectoryError` is raised when a parent of the local path is a file
    except (FileNotFoundError, NotADirectoryError):
        return False


def _log_missing_images(annotation_source: str, missing_paths: list[str]) -> None:
    """Emit a single warning summarising images skipped due to no DB match."""
    if not missing_paths:
        return
    logger.warning(
        "Annotation source '%s': skipped %d annotation(s) because no matching "
        "image was found in the dataset. First %d unmatched path(s): %s",
        annotation_source,
        len(missing_paths),
        min(5, len(missing_paths)),
        missing_paths[:5],
    )


def _create_coco_input(
    annotations_json: PathLike, task: AnnotationFileTask
) -> COCOObjectDetectionInput | COCOInstanceSegmentationInput:
    if task == AnnotationFileTask.INSTANCE_SEGMENTATION:
        return COCOInstanceSegmentationInput(input_file=annotations_json)
    return COCOObjectDetectionInput(input_file=annotations_json)


def _create_yolo_input(
    data_yaml: Path, split: str, task: AnnotationFileTask
) -> YOLOv8ObjectDetectionInput | YOLOv8InstanceSegmentationInput:
    if task == AnnotationFileTask.INSTANCE_SEGMENTATION:
        return YOLOv8InstanceSegmentationInput(input_file=data_yaml, input_split=split)
    return YOLOv8ObjectDetectionInput(input_file=data_yaml, input_split=split)
