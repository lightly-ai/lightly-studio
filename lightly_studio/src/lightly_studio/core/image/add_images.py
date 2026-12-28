"""Functions to add samples and their annotations to a dataset in the database."""

from __future__ import annotations

import itertools
import json
import logging
import posixpath
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import fsspec
import PIL
from labelformat.model.image import Image
from labelformat.model.instance_segmentation import (
    InstanceSegmentationInput,
)
from labelformat.model.object_detection import ObjectDetectionInput
from labelformat.utils import ImageDimensionError
from sqlmodel import Session
from tqdm import tqdm

from lightly_studio.core import path_utils
from lightly_studio.core.file_outcome_report import (
    BROKEN_IMAGE_ERRORS,
    FileOutcome,
    FileOutcomeReport,
)
from lightly_studio.core.image import add_annotations
from lightly_studio.dataset import remote_storage
from lightly_studio.models.caption import CaptionCreate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.image import AddImagesResult, ImageCreate
from lightly_studio.resolvers import (
    image_resolver,
    sample_resolver,
    tag_resolver,
)
from lightly_studio.transport import active_transport
from lightly_studio.transport.ingestion_transport import IngestionTransport
from lightly_studio.type_definitions import PathLike
from lightly_studio.utils import parallelize

logger = logging.getLogger(__name__)

# Constants
SAMPLE_BATCH_SIZE = 32  # Number of samples to process in a single batch
# In remote mode each batch is one server job, and the client polls it once a second
COCO_CAPTION_BATCH_SIZE = 200
# Cloud backends read ahead 5-50 MiB by default. Use 256 KiB chunks for image probes.
_IMAGE_PROBE_BLOCK_SIZE = 256 * 1024


@dataclass(frozen=True)
class LoadedImages:
    """The input images of an ingestion that are in the collection.

    Attributes:
        created_sample_ids: The IDs of the samples that the ingestion created.
        sample_ids: The IDs of all input images in the collection, also from an earlier run.
    """

    created_sample_ids: list[UUID]
    sample_ids: list[UUID]


class BrokenImageCollector:
    """Records broken images as ``BROKEN`` once each, usable as a labelformat ``on_error`` hook.

    It owns the ``FileOutcomeReport`` it writes to. Internal dedup keeps a file recorded once even
    if it surfaces in more than one scan.
    """

    def __init__(self, report: FileOutcomeReport | None = None) -> None:
        """Record into ``report``, creating a fresh one when the caller passes ``None``."""
        self.report = report if report is not None else FileOutcomeReport()
        self._recorded_paths: set[str] = set()

    def __call__(self, path: Path, error: Exception) -> None:
        """Record ``path`` as ``BROKEN`` once; re-raise any non-dimension-read error."""
        if not isinstance(error, ImageDimensionError):
            raise error
        path_str = str(path)
        if path_str in self._recorded_paths:
            return
        self._recorded_paths.add(path_str)
        self.report.record(path=path_str, outcome=FileOutcome.BROKEN)


def load_into_dataset_from_paths(
    session: Session,
    root_collection_id: UUID,
    image_paths: Iterable[str],
    show_progress: bool = True,
) -> dict[str, UUID]:
    """Load images from file paths into the dataset.

    Args:
        session: The database session.
        root_collection_id: The ID of the dataset to load images into.
        image_paths: An iterable of file paths to the images to load.
        show_progress: Whether to display a progress bar and final summary of loading results.

    Returns:
        A mapping from normalized `file_path_abs` to the UUID of the created sample. A
        path that was skipped (already present, missing, or broken) has no entry, so the
        mapping is not guaranteed to cover every input path.

    Raises:
        AllInputFilesFailedError: If at least one file was attempted and every
            attempted file was missing or broken.
    """
    # Normalize all paths up front so the database check can happen once, before the
    # main processing loop, instead of once per batch.
    normalized_paths = [path_utils.normalize_path_root(image_path) for image_path in image_paths]
    # The set starts with paths already in the database and grows with paths seen in this
    # call, so both already-present and in-run duplicate paths are skipped before batching.
    seen_or_existing_paths = _get_existing_paths_set(
        session=session,
        collection_id=root_collection_id,
        file_paths_abs=normalized_paths,
    )

    samples_to_create: list[ImageCreate] = []
    created_path_to_id: dict[str, UUID] = {}

    report = FileOutcomeReport()

    paths_to_probe: list[str] = []
    for normalized_path in normalized_paths:
        if normalized_path in seen_or_existing_paths:
            report.record(path=normalized_path, outcome=FileOutcome.ALREADY_PRESENT)
        else:
            paths_to_probe.append(normalized_path)

    probe_results = _probe_images(paths=paths_to_probe)

    for path, probe_result in tqdm(
        iterable=probe_results,
        total=len(paths_to_probe),
        desc="Processing images",
        unit=" images",
        disable=not show_progress,
    ):
        if path in seen_or_existing_paths:
            report.record(path=path, outcome=FileOutcome.ALREADY_PRESENT)
            continue
        if isinstance(probe_result, FileOutcome):
            report.record(path=path, outcome=probe_result)
            continue

        with report.track(path=path):
            width, height = probe_result

            sample = ImageCreate(
                file_name=Path(path).name,
                file_path_abs=path,
                width=width,
                height=height,
            )
            seen_or_existing_paths.add(path)
            samples_to_create.append(sample)

            # Process batch when it reaches SAMPLE_BATCH_SIZE
            if len(samples_to_create) >= SAMPLE_BATCH_SIZE:
                created_path_to_id.update(
                    _create_batch_samples(
                        session=session,
                        collection_id=root_collection_id,
                        samples=samples_to_create,
                    )
                )
                samples_to_create = []

    # Handle remaining samples
    if samples_to_create:
        created_path_to_id.update(
            _create_batch_samples(
                session=session, collection_id=root_collection_id, samples=samples_to_create
            )
        )

    report.log_summary()
    report.raise_if_all_failed()
    return created_path_to_id


def create_images(
    session: Session, collection_id: UUID, images: Sequence[ImageCreate]
) -> AddImagesResult:
    """Create the images whose files exist and that are not in the collection yet.

    The caller gives the dimensions, so the files are not opened. An image that is in the
    collection or earlier in `images` is skipped as already present.

    Args:
        session: The database session.
        collection_id: The ID of the collection to create the images in.
        images: The images to create.

    Returns:
        The sample ID of each new image by its path, and the outcome of each input image.
    """
    seen_or_existing_paths = _get_existing_paths_set(
        session=session,
        collection_id=collection_id,
        file_paths_abs=[image.file_path_abs for image in images],
    )
    outcomes: list[FileOutcome] = []
    batch: list[ImageCreate] = []
    created_path_to_id: dict[str, UUID] = {}
    for image in images:
        outcome = _classify_new_image(path=image.file_path_abs, seen_paths=seen_or_existing_paths)
        outcomes.append(outcome)
        if outcome != FileOutcome.ADDED:
            continue
        seen_or_existing_paths.add(image.file_path_abs)
        batch.append(image)
        if len(batch) >= SAMPLE_BATCH_SIZE:
            created_path_to_id.update(
                _create_batch_samples(session=session, collection_id=collection_id, samples=batch)
            )
            batch = []
    if batch:
        created_path_to_id.update(
            _create_batch_samples(session=session, collection_id=collection_id, samples=batch)
        )
    return AddImagesResult(sample_ids=created_path_to_id, outcomes=outcomes)


def load_into_dataset_from_labelformat(  # noqa: PLR0913
    ingestion: IngestionTransport,
    root_collection_id: UUID,
    input_labels: ObjectDetectionInput | InstanceSegmentationInput,
    images_path: PathLike,
    collection_name: str | None = None,
    limit: int | None = None,
    broken_image_collector: BrokenImageCollector | None = None,
) -> LoadedImages:
    """Load samples and their annotations from a labelformat input into the dataset.

    Args:
        ingestion: The transport that adds the images.
        root_collection_id: The ID of the root collection to load samples into.
        input_labels: The labelformat input containing images and annotations.
        images_path: The path to the directory containing the images.
        collection_name: Optional name for the annotation collection.
        limit: Maximum number of samples to load. By default, all samples are loaded.
        broken_image_collector: Collector from a caller's construction-time scan (Pascal VOC),
            so its broken images share this run's report. When ``None``, one is created here.

    Returns:
        The created samples and all input images in the collection.

    Raises:
        AllInputFilesFailedError: If at least one file was attempted and every
            attempted file was missing or broken.

    """
    images_root_abs = path_utils.normalize_path_root(images_path)

    # Some formats open images to read the dimensions during the get_images() and get_labels() scans
    # Collector is used to record BROKEN images and skip, preventing abort of the ingest. Pascal VOC
    # scans at construction and passes its collector in, so its report is reused here.
    if broken_image_collector is None:
        broken_image_collector = BrokenImageCollector()
    report = broken_image_collector.report
    input_labels.on_error = broken_image_collector  # type: ignore[union-attr]

    # Scan all images, also those after `limit`, so that the report counts every broken image.
    for _ in input_labels.get_images():
        pass

    # Phase 1: Sample creation
    labels: Iterable[object] = input_labels.get_labels()
    if limit is not None:
        labels = itertools.islice(labels, limit)
    images: list[ImageCreate] = []
    for image_data in tqdm(labels, desc="Processing images", unit=" images"):
        image: Image = image_data.image  # type: ignore[attr-defined]
        images.append(
            ImageCreate(
                file_name=str(image.filename),
                file_path_abs=posixpath.join(images_root_abs, str(image.filename)),
                width=image.width,
                height=image.height,
            )
        )
    result = ingestion.add_images(collection_id=root_collection_id, images=images)
    _record_outcomes(report=report, images=images, outcomes=result.outcomes)
    created_sample_ids = list(result.sample_ids.values())

    # Phase 2: Annotate also existing images without annotations, e.g. after an interrupted run.
    path_to_sample_id = _get_sample_ids_of_input(
        root_collection_id=root_collection_id, images=images, result=result
    )
    existing_sample_ids = set(path_to_sample_id.values()) - set(created_sample_ids)
    sample_ids_to_annotate = set(path_to_sample_id.values()) - _get_annotated_sample_ids(
        root_collection_id=root_collection_id,
        annotation_source=collection_name or SampleType.ANNOTATION.value.lower(),
        sample_ids=existing_sample_ids,
    )
    if sample_ids_to_annotate:
        paths_to_annotate = {
            path
            for path, sample_id in path_to_sample_id.items()
            if sample_id in sample_ids_to_annotate
        }
        add_annotations.add_annotations_from_labelformat(
            root_collection_id=root_collection_id,
            input_labels=input_labels,
            images_root=images_root_abs,
            collection_name=collection_name,
            restrict_to_sample_ids=sample_ids_to_annotate,
            # Labels after `limit` must not fail the import.
            stop_after_paths=None if limit is None else paths_to_annotate,
        )

    report.log_summary()
    report.raise_if_all_failed()
    return LoadedImages(
        created_sample_ids=created_sample_ids, sample_ids=list(path_to_sample_id.values())
    )


def load_into_dataset_from_coco_captions(
    ingestion: IngestionTransport,
    root_collection_id: UUID,
    annotations_json: PathLike,
    images_path: PathLike,
    limit: int | None = None,
) -> LoadedImages:
    """Load samples and captions from a COCO captions file into the dataset.

    Args:
        ingestion: The transport that adds the images.
        root_collection_id: Identifier of the root collection that receives the samples.
        annotations_json: Path to the COCO captions annotations file.
        images_path: Directory containing the referenced images.
        limit: Maximum number of samples to load. By default, all samples are loaded.

    Returns:
        The created samples and all input images in the collection.

    Raises:
        AllInputFilesFailedError: If at least one file was attempted and every
            attempted file was missing.

    Notes:
        Image dimensions come from the annotation metadata and the file is never
        opened here, so a broken file cannot be detected on this path; that is
        deferred to the embedding step. Only a missing referenced path is
        classified as a failure (recorded as ``MISSING``).
    """
    with fsspec.open(str(annotations_json), "r") as file:
        coco_payload = json.load(file)

    # A slice with limit=None returns the full list.
    images: list[dict[str, object]] = coco_payload.get("images", [])[:limit]
    captions_by_image_id = _group_captions_by_image_id(
        annotations=coco_payload.get("annotations", [])
    )

    images_root_abs = path_utils.normalize_path_root(path=images_path)
    images_to_add: list[ImageCreate] = []
    path_to_captions: dict[str, list[str]] = {}
    for image_info in images:
        image_id = image_info["id"]
        if not isinstance(image_id, int):
            continue
        width = image_info["width"] if isinstance(image_info["width"], int) else 0
        height = image_info["height"] if isinstance(image_info["height"], int) else 0
        image = ImageCreate(
            file_name=str(image_info["file_name"]),
            file_path_abs=posixpath.join(images_root_abs, str(image_info["file_name"])),
            width=width,
            height=height,
        )
        images_to_add.append(image)
        # A later duplicate of a path is skipped, so the first one gives the captions.
        path_to_captions.setdefault(image.file_path_abs, captions_by_image_id.get(image_id, []))

    report = FileOutcomeReport()
    created_sample_ids: list[UUID] = []
    input_path_to_sample_id: dict[str, UUID] = {}
    # Write captions per batch; a rerun adds captions to existing images that have none.
    with tqdm(total=len(images_to_add), desc="Processing images", unit=" images") as progress:
        for batch_start in range(0, len(images_to_add), COCO_CAPTION_BATCH_SIZE):
            batch = images_to_add[batch_start : batch_start + COCO_CAPTION_BATCH_SIZE]
            result = ingestion.add_images(collection_id=root_collection_id, images=batch)
            _record_outcomes(report=report, images=batch, outcomes=result.outcomes)
            path_to_sample_id = _get_sample_ids_of_input(
                root_collection_id=root_collection_id, images=batch, result=result
            )
            captioned_sample_ids = _get_captioned_sample_ids(
                sample_ids=set(path_to_sample_id.values()) - set(result.sample_ids.values())
            )
            path_to_uncaptioned_sample_id = {
                path: sample_id
                for path, sample_id in path_to_sample_id.items()
                if sample_id not in captioned_sample_ids
            }
            _process_batch_captions(
                collection_id=root_collection_id,
                path_to_sample_id=path_to_uncaptioned_sample_id,
                path_to_captions=path_to_captions,
            )
            created_sample_ids.extend(result.sample_ids.values())
            input_path_to_sample_id.update(path_to_sample_id)
            progress.update(len(batch))

    report.log_summary()
    report.raise_if_all_failed()
    return LoadedImages(
        created_sample_ids=created_sample_ids,
        sample_ids=list(input_path_to_sample_id.values()),
    )


def tag_samples_by_directory(
    session: Session,
    collection_id: UUID,
    input_path: PathLike,
    sample_ids: list[UUID],
    tag_depth: int,
) -> None:
    """Tags samples by the leading directory levels of their path below input_path.

    For ``tag_depth=N`` each sample is tagged with the names of the first ``N``
    directory levels below ``input_path``, or fewer if the sample is nested less
    deeply, so a sample may receive several tags. Samples that lie directly in
    ``input_path`` are not tagged.

    Args:
        session: The database session.
        collection_id: The collection the samples belong to.
        input_path: The root path the samples were loaded from.
        sample_ids: The ids of the samples to tag.
        tag_depth: The number of leading directory levels to tag by. ``tag_depth=0``
            skips tagging.

    Raises:
        ValueError: If tag_depth is negative.
    """
    # TODO (Mihnea, 08/2026): Consider refactoring this, as it is getting quite big.
    if tag_depth < 0:
        raise ValueError(f"tag_depth must be non-negative, got {tag_depth}.")
    if tag_depth == 0:
        return

    input_path_abs = path_utils.normalize_path_root(input_path)

    newly_created_images = image_resolver.get_many_by_id(
        session=session,
        sample_ids=sample_ids,
    )

    logger.info(f"Adding directory tags to {len(sample_ids)} new samples.")
    tag_name_to_sample_ids: defaultdict[str, list[UUID]] = defaultdict(list)
    for image in newly_created_images:
        sample_path_abs = Path(image.file_path_abs)
        relative_path = sample_path_abs.relative_to(input_path_abs)

        # relative_path.parts holds the directory levels followed by the file name,
        # so the number of directory levels is one less than the number of parts.
        num_directory_levels = len(relative_path.parts) - 1
        for tag_name in relative_path.parts[: min(tag_depth, num_directory_levels)]:
            if tag_name:
                tag_name_to_sample_ids[tag_name].append(image.sample_id)

    for tag_name, s_ids in tag_name_to_sample_ids.items():
        tag = tag_resolver.get_or_create_sample_tag_by_name(
            session=session,
            collection_id=collection_id,
            tag_name=tag_name,
        )
        tag_resolver.add_sample_ids_to_tag_id(
            session=session,
            tag_id=tag.tag_id,
            sample_ids=s_ids,
        )
    logger.info(f"Created {len(tag_name_to_sample_ids)} tags from directories.")


def _group_captions_by_image_id(
    annotations: list[dict[str, object]],
) -> dict[int, list[str]]:
    """Group non-empty COCO caption strings by their image id.

    Args:
        annotations: The ``annotations`` entries from a COCO captions payload.

    Returns:
        A mapping from image id to its list of non-empty caption strings.
    """
    captions_by_image_id: dict[int, list[str]] = defaultdict(list)
    for annotation in annotations:
        image_id = annotation["image_id"]
        caption = annotation["caption"]
        if not isinstance(image_id, int):
            continue
        if not isinstance(caption, str):
            continue
        caption_text = caption.strip()
        if not caption_text:
            continue
        captions_by_image_id[image_id].append(caption_text)
    return captions_by_image_id


def _get_sample_ids_of_input(
    root_collection_id: UUID, images: Sequence[ImageCreate], result: AddImagesResult
) -> dict[str, UUID]:
    """Return the sample ID of each input image that is in the collection, by its path."""
    present_paths = [
        image.file_path_abs
        for image, outcome in zip(images, result.outcomes, strict=True)
        if outcome == FileOutcome.ALREADY_PRESENT
    ]
    existing_path_to_id = (
        active_transport.get_transport().samples.get_image_ids_by_paths(
            collection_id=root_collection_id, file_paths=present_paths
        )
        if present_paths
        else {}
    )
    return {**existing_path_to_id, **result.sample_ids}


def _get_annotated_sample_ids(
    root_collection_id: UUID, annotation_source: str, sample_ids: set[UUID]
) -> set[UUID]:
    """Return the samples that have at least one annotation in the annotation source."""
    if not sample_ids:
        return set()
    transport = active_transport.get_transport()
    annotation_collection = transport.collections.get_by_name(
        name=annotation_source, parent_collection_id=root_collection_id
    )
    if annotation_collection is None:
        return set()
    annotations = transport.annotations.get_by_sample_ids_and_collection(
        sample_ids=list(sample_ids),
        annotation_collection_id=annotation_collection.collection_id,
    )
    return {annotation.parent_sample_id for annotation in annotations}


def _get_captioned_sample_ids(sample_ids: set[UUID]) -> set[UUID]:
    """Return the samples that have at least one caption."""
    if not sample_ids:
        return set()
    captions = active_transport.get_transport().captions.get(parent_sample_ids=list(sample_ids))
    return {caption.parent_sample_id for caption in captions}


def _probe_images(
    paths: list[str],
) -> Iterable[tuple[str, tuple[int, int] | FileOutcome]]:
    """Probe paths serially for local input or concurrently for remote input."""
    remote_storage.configure_connections(paths=paths)
    max_workers = remote_storage.image_probe_workers(paths=paths)
    probe_inputs = map(_resolve_probe_input, paths)
    if max_workers == 1:
        return map(_probe_image, probe_inputs)
    return parallelize.thread_imap_lazy(
        function=_probe_image,
        iterable=probe_inputs,
        max_workers=max_workers,
        buffer_size=max_workers,
    )


def _resolve_probe_input(
    path: str,
) -> tuple[str, fsspec.AbstractFileSystem, str]:
    """Resolve a filesystem on the caller thread so workers share cached clients."""
    filesystem, filesystem_path = fsspec.core.url_to_fs(path)
    return path, filesystem, filesystem_path


def _probe_image(
    probe_input: tuple[str, fsspec.AbstractFileSystem, str],
) -> tuple[str, tuple[int, int] | FileOutcome]:
    """Read one image's dimensions without touching shared mutable state."""
    path, filesystem, filesystem_path = probe_input
    if not filesystem.exists(filesystem_path):
        return path, FileOutcome.MISSING
    try:
        with (
            filesystem.open(
                filesystem_path,
                mode="rb",
                block_size=_IMAGE_PROBE_BLOCK_SIZE,
            ) as file,
            PIL.Image.open(file) as image,
        ):
            dimensions = image.size
    except BROKEN_IMAGE_ERRORS:
        return path, FileOutcome.BROKEN
    return path, dimensions


def _record_outcomes(
    report: FileOutcomeReport, images: Sequence[ImageCreate], outcomes: Sequence[FileOutcome]
) -> None:
    """Record the outcome of each image in the report."""
    for image, outcome in zip(images, outcomes, strict=True):
        report.record(path=image.file_path_abs, outcome=outcome)


def _classify_new_image(path: str, seen_paths: set[str]) -> FileOutcome:
    """Return ALREADY_PRESENT, MISSING, or ADDED for an image that has known dimensions."""
    if path in seen_paths:
        return FileOutcome.ALREADY_PRESENT
    if not _file_exists(path):
        return FileOutcome.MISSING
    return FileOutcome.ADDED


def _file_exists(path: str) -> bool:
    """Return whether ``path`` resolves to an existing file on its fsspec backend.

    Shared by the ingest paths to classify a missing input file, so the
    existence check stays consistent across path, labelformat, and COCO-caption
    ingest.

    Args:
        path: The absolute file path to check.

    Returns:
        ``True`` if the path exists, ``False`` otherwise.
    """
    fs, fs_path = fsspec.core.url_to_fs(path)
    return bool(fs.exists(fs_path))


def _get_existing_paths_set(
    session: Session, collection_id: UUID, file_paths_abs: Sequence[str]
) -> set[str]:
    """Return the set of file paths that already exist in the collection.

    The database is queried once, up front, so callers can skip already-present paths in
    their main processing loop instead of re-checking the database per batch.

    Args:
        session: The database session.
        collection_id: The ID of the collection to check for existing paths.
        file_paths_abs: The absolute file paths to check.

    Returns:
        The subset of ``file_paths_abs`` that are already present in the collection.
    """
    # Deduplicate before querying so duplicate-heavy inputs don't cause avoidable batching.
    unique_file_paths_abs = list(dict.fromkeys(file_paths_abs))
    _, existing_paths = sample_resolver.filter_new_paths(
        session=session,
        collection_id=collection_id,
        file_paths_abs=unique_file_paths_abs,
    )
    return set(existing_paths)


def _create_batch_samples(
    session: Session, collection_id: UUID, samples: list[ImageCreate]
) -> dict[str, UUID]:
    """Create the batch samples.

    Existence in the database is checked by the caller before the processing loop, so
    this function creates every sample it is given without filtering.

    Args:
        session: The database session.
        collection_id: The ID of the collection to create samples in.
        samples: The samples to create.

    Returns:
        A mapping from file paths to the created sample IDs.
    """
    created_sample_ids = image_resolver.create_many(
        session=session, collection_id=collection_id, samples=samples
    )
    return {
        sample.file_path_abs: sample_id for sample, sample_id in zip(samples, created_sample_ids)
    }


def _process_batch_captions(
    collection_id: UUID,
    path_to_sample_id: Mapping[str, UUID],
    path_to_captions: Mapping[str, list[str]],
) -> None:
    """Process captions for a batch of samples."""
    if len(path_to_sample_id) == 0:
        return

    captions_to_create: list[CaptionCreate] = []

    for sample_path, sample_id in path_to_sample_id.items():
        captions = path_to_captions[sample_path]
        if not captions:
            continue

        for caption_text in captions:
            caption = CaptionCreate(
                parent_sample_id=sample_id,
                text=caption_text,
            )
            captions_to_create.append(caption)

    active_transport.get_transport().captions.add(
        parent_collection_id=collection_id, captions=captions_to_create
    )
