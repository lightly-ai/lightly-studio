"""Functions to add videos to a dataset in the database."""

from __future__ import annotations

import collections
import itertools
import logging
import math
import os
import posixpath
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, cast
from uuid import UUID

import fsspec
from av import FFmpegError
from av.video.frame import VideoFrame as AVVideoFrame
from labelformat.model.instance_segmentation_track import (
    InstanceSegmentationTrackInput,
    SingleInstanceSegmentationTrack,
    VideoInstanceSegmentationTrack,
)
from labelformat.model.object_detection_track import (
    ObjectDetectionTrackInput,
    SingleObjectDetectionTrack,
    VideoObjectDetectionTrack,
)
from PIL import Image
from sqlmodel import Session
from tqdm import tqdm

from lightly_studio.core import labelformat_helpers, path_utils
from lightly_studio.core.dataset_query import query_expr_conversion, transport_query
from lightly_studio.core.dataset_query.video_frame_sample_field import VideoFrameSampleField
from lightly_studio.core.file_outcome_report import (
    BrokenInputFileError,
    FileOutcome,
    FileOutcomeReport,
    InputFileError,
    MissingInputFileError,
)
from lightly_studio.core.video import frame_decoding, video_reader
from lightly_studio.dataset import fsspec_lister, remote_storage
from lightly_studio.embed import embed_samples
from lightly_studio.models.annotation.annotation_base import (
    AnnotationCreate,
    AnnotationView,
)
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import SampleQueryRequest, VideoFrameSampleRecord
from lightly_studio.models.video import VideoCreate, VideoFrameCreate
from lightly_studio.resolvers import (
    collection_resolver,
    sample_resolver,
    video_frame_resolver,
    video_resolver,
)
from lightly_studio.transport import active_transport
from lightly_studio.transport.studio_transport import StudioTransport
from lightly_studio.utils import parallelize

logger = logging.getLogger(__name__)

DEFAULT_VIDEO_CHANNEL = 0
# Number of samples to process in a single batch
SAMPLE_BATCH_SIZE = 128

# Bound read-ahead; the current video and I/O buffers use additional memory.
_MAX_FETCH_WORKERS = 3
_MAX_BUFFERED_VIDEO_BYTES = 128 * 2**20

# Video file extensions
# These are commonly supported by PyAV/FFmpeg.
VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".webm",
    ".flv",
    ".wmv",
}


@dataclass
class FrameExtractionContext:
    """Lightweight container for the metadata needed during frame extraction."""

    session: Session
    collection_id: UUID
    video_sample_id: UUID
    embed_frames: bool = False


@dataclass
class VideoLoadContext:
    """Loop-invariant settings shared while loading a batch of videos into a collection."""

    session: Session
    collection_id: UUID
    video_frames_collection_id: UUID
    video_channel: int
    num_decode_threads: int
    use_hardware_decoder: bool
    target_fps: float | None
    embed_frames: bool


@dataclass
class _FetchedVideo:
    """Fetched bytes, an input error, or no content when buffering was skipped."""

    path: str
    content: bytes | None = None
    error: InputFileError | None = None


def collect_video_file_paths(
    path: str, allowed_extensions: Sequence[str] | None, limit: int | None
) -> list[str]:
    """Return the video files in a folder. None as `allowed_extensions` uses VIDEO_EXTENSIONS."""
    if allowed_extensions:
        allowed_extensions_set = {ext.lower() for ext in allowed_extensions}
    else:
        allowed_extensions_set = VIDEO_EXTENSIONS
    return list(
        fsspec_lister.iter_files_from_path(
            path=path, allowed_extensions=allowed_extensions_set, limit=limit
        )
    )


def load_into_collection_from_paths(  # noqa: PLR0913
    session: Session,
    collection_id: UUID,
    video_paths: Iterable[str],
    video_channel: int = DEFAULT_VIDEO_CHANNEL,
    num_decode_threads: int | None = None,
    show_progress: bool = True,
    target_fps: float | None = None,
    embed_frames: bool = False,
    use_hardware_decoder: bool = True,
) -> tuple[dict[str, UUID], list[UUID]]:
    """Load video samples from file paths into the dataset using PyAV.

    Args:
        session: The database session.
        collection_id: The ID of the collection to load video samples into. It should have
        sample_type == SampleType.VIDEO.
        video_paths: An iterable of file paths to the videos to load.
        video_channel: The video channel from which frames are loaded.
        num_decode_threads: Optional override for the number of FFmpeg decode threads.
            If omitted, the available CPU cores - 1 (max 16) are used.
        show_progress: Whether to display a progress bar and final summary of loading results.
        target_fps: Optional target frame rate for subsampling. When set below the source
            frame rate, only selected frames are kept. frame_number values remain
            original. Must be greater than 0.
        embed_frames: If True, generate image embeddings for extracted video frames during
            decoding. Requires an image-compatible embedding model.
        use_hardware_decoder: Try available hardware decoders before using software.

    Returns:
        A tuple containing:
            - A mapping from normalized `file_path_abs` to the UUID of the created video
              sample. A path that was skipped (already present, missing, or broken) has
              no entry, so the mapping is not guaranteed to cover every input path.
            - List of UUIDs of the created video frame samples
    """
    if target_fps is not None and target_fps <= 0:
        raise ValueError(f"target_fps must be greater than 0, got {target_fps}.")

    created_video_path_to_id: dict[str, UUID] = {}
    created_video_frame_sample_ids: list[UUID] = []
    # Normalize up front so the returned mapping is keyed consistently with images, and so
    # a relative single-file path is not stored as a relative `file_path_abs`.
    video_paths_list = [path_utils.normalize_path_root(video_path) for video_path in video_paths]
    # The set starts with paths already in the database and grows with paths seen in this
    # call, so both already-present and in-run duplicate paths are skipped.
    _, existing_paths = sample_resolver.filter_new_paths(
        session=session,
        collection_id=collection_id,
        file_paths_abs=video_paths_list,
    )
    seen_or_existing_paths = set(existing_paths)
    report = FileOutcomeReport()
    # Get the video frames collection ID
    video_frames_collection_id = collection_resolver.get_or_create_child_collection(
        session=session, collection_id=collection_id, sample_type=SampleType.VIDEO_FRAME
    )
    effective_embed_frames = embed_frames and embed_samples.has_frame_embedder(
        session=session, collection_id=video_frames_collection_id
    )
    if embed_frames and not effective_embed_frames:
        logger.warning("No embedding model loaded. Skipping frame embedding generation.")

    load_context = VideoLoadContext(
        session=session,
        collection_id=collection_id,
        video_frames_collection_id=video_frames_collection_id,
        video_channel=video_channel,
        num_decode_threads=(
            _default_decode_threads() if num_decode_threads is None else num_decode_threads
        ),
        use_hardware_decoder=use_hardware_decoder,
        target_fps=target_fps,
        embed_frames=effective_embed_frames,
    )

    paths_to_load: list[str] = []
    for video_path in video_paths_list:
        if video_path in seen_or_existing_paths:
            report.record(path=video_path, outcome=FileOutcome.ALREADY_PRESENT)
            continue
        seen_or_existing_paths.add(video_path)
        paths_to_load.append(video_path)

    fetched_videos = tqdm(
        _fetch_videos(video_paths=paths_to_load),
        desc="Loading frames from videos",
        unit=" video",
        total=len(paths_to_load),
        disable=not show_progress,
    )
    for fetched in fetched_videos:
        with report.track(path=fetched.path):
            if fetched.error is not None:
                raise fetched.error
            video_sample_id, frame_sample_ids = _load_video_from(
                context=load_context, fetched=fetched
            )
            created_video_path_to_id[fetched.path] = video_sample_id
            created_video_frame_sample_ids.extend(frame_sample_ids)

    report.log_summary()
    report.raise_if_all_failed()

    return created_video_path_to_id, created_video_frame_sample_ids


def _fetch_videos(video_paths: list[str]) -> Iterator[_FetchedVideo]:
    """Prefetch bytes; decoding, database writes, and embedding stay on the caller."""
    yield from parallelize.thread_imap_lazy(
        function=_fetch_video, iterable=video_paths, max_workers=_MAX_FETCH_WORKERS
    )


def _fetch_video(video_path: str) -> _FetchedVideo:
    """Buffer small remote videos; return input errors so ingestion can continue."""
    try:
        fs, fs_path = fsspec.core.url_to_fs(url=video_path)
        video_size = fs.info(fs_path).get("size")
        if (
            not remote_storage.is_remote(video_path)
            or video_size is None
            or video_size > _MAX_BUFFERED_VIDEO_BYTES
        ):
            return _FetchedVideo(path=video_path)
        return _FetchedVideo(path=video_path, content=fs.cat_file(fs_path))
    except FileNotFoundError:
        return _FetchedVideo(path=video_path, error=MissingInputFileError())
    except OSError:
        return _FetchedVideo(path=video_path, error=BrokenInputFileError())


def _load_video_from(context: VideoLoadContext, fetched: _FetchedVideo) -> tuple[UUID, list[UUID]]:
    """Decode buffered bytes or open the original file."""
    if fetched.content is not None:
        return _load_single_video(
            context=context, video_path=fetched.path, video_file=BytesIO(fetched.content)
        )
    # ``_load_single_video`` takes ownership of the file object and closes it.
    fs, fs_path = fsspec.core.url_to_fs(url=fetched.path)
    return _load_single_video(
        context=context, video_path=fetched.path, video_file=fs.open(path=fs_path, mode="rb")
    )


def _load_single_video(
    context: VideoLoadContext,
    video_path: str,
    video_file: BinaryIO,
) -> tuple[UUID, list[UUID]]:
    """Load one video and its frames, returning the created video and frame sample IDs.

    Raises a ``FileOutcomeReport`` error (broken) when the video cannot be loaded, so the
    caller's ``report.track`` block can record the outcome.
    """
    try:
        # Open the container first: if this fails there is nothing to close, so the
        # failed open is translated into a broken-file signal at this I/O boundary.
        try:
            reader = video_reader.VideoReader(
                file=video_file,
                video_channel=context.video_channel,
                use_hardware_decoder=context.use_hardware_decoder,
                num_decode_threads=context.num_decode_threads,
            )
        except (OSError, FFmpegError) as e:
            raise BrokenInputFileError() from e

        try:
            # Translate a failed header read into a broken-file signal; any other
            # exception propagates rather than being recorded.
            try:
                video_stream = reader.stream

                # Get video metadata
                # average_rate is None for streams with no declared rate.
                framerate = float(video_stream.average_rate) if video_stream.average_rate else 0.0
                video_width = video_stream.width or 0
                video_height = video_stream.height or 0
                if video_stream.duration and video_stream.time_base:
                    video_duration = float(video_stream.duration * video_stream.time_base)
                else:
                    video_duration = None
            except (OSError, IndexError, FFmpegError) as e:
                raise BrokenInputFileError() from e

            # Create video sample
            video_sample_ids = video_resolver.create_many(
                session=context.session,
                collection_id=context.collection_id,
                samples=[
                    VideoCreate(
                        file_path_abs=video_path,
                        width=video_width,
                        height=video_height,
                        duration_s=video_duration,
                        fps=framerate,
                        file_name=Path(video_path).name,
                    )
                ],
            )

            if len(video_sample_ids) != 1:
                raise RuntimeError(f"There was an error adding {video_path} to the dataset.")

            # Create video frame samples by parsing all frames
            extraction_context = FrameExtractionContext(
                session=context.session,
                collection_id=context.video_frames_collection_id,
                video_sample_id=video_sample_ids[0],
                embed_frames=context.embed_frames,
            )
            try:
                frame_sample_ids = _create_video_frame_samples(
                    context=extraction_context,
                    reader=reader,
                    target_fps=context.target_fps,
                )
            except (OSError, FFmpegError) as e:
                # A frame that fails to decode mid-stream leaves the already-committed video row
                # and any flushed frame batches behind. Remove them so a broken video leaves no
                # rows, then translate the failure into a broken-file signal so the caller's
                # report.track records it and the run continues instead of aborting.
                video_resolver.delete_with_frames(
                    session=context.session, video_sample_id=video_sample_ids[0]
                )
                raise BrokenInputFileError() from e

            return video_sample_ids[0], frame_sample_ids
        finally:
            # Always release the native FFmpeg container once it has been opened, even
            # if metadata reads, sample creation, or frame extraction raised.
            reader.close()
    finally:
        video_file.close()


def load_video_annotations_from_labelformat(  # noqa: PLR0913
    collection_id: UUID,
    dataset_id: UUID,
    video_paths: Iterable[str],
    input_labels: ObjectDetectionTrackInput | InstanceSegmentationTrackInput,
    input_labels_paths_root: Path | str,
    limit: int | None = None,
    embed_frames: bool = False,
) -> list[UUID]:
    """Add videos and their frame annotations from a labelformat input to the dataset.

    Writes through the active transport. An error for the annotations of a video keeps the videos
    and the annotations that are already added. A video that is already in the dataset gets only the
    annotations that are not in the default annotation source, so a second run completes an
    interrupted run.

    Important: due to the missing file extension for the video file names in YouTube-VIS,
    this method assumes that "full path w/o suffix" of the videos in the dataset are unique!
    File handling per video file name specified in YouTube-VIS:
    - A) The file name contains the file extension: (input_labels_paths_root/file_name)
    - B) The file name does not contains the file extension:
        A file with matching "path w/o suffix" is used

    Args:
        collection_id: The ID of the video collection to load annotations into.
        dataset_id: The ID of the dataset this collection belongs to.
        video_paths: An iterable of file paths to the videos to load.
            Note: This is used for file names from input_labels, that don't have a file extension.
        input_labels: The labelformat input containing video annotations.
        input_labels_paths_root: The root path for the paths in input_labels.
        limit: Maximum number of samples to load. By default, all samples are loaded.
            Annotations of videos beyond the limit are skipped.
        embed_frames: If True, generate image embeddings for extracted video frames during
            decoding. Requires an image-compatible embedding model.

    Returns:
        The UUIDs of the created video samples.
    """
    root_path = path_utils.normalize_path_root(path=input_labels_paths_root)
    video_paths_labelformat = _resolve_video_paths_from_labelformat(
        input_labels=input_labels, root_path=root_path, video_paths=video_paths, limit=limit
    )

    transport = active_transport.get_transport()
    created_video_path_to_id = transport.ingestion.add_videos(
        collection_id=collection_id,
        paths=video_paths_labelformat,
        embed_frames=embed_frames,
        target_fps=None,
    )
    created_sample_ids = list(created_video_path_to_id.values())

    # In YouTube-VIS, the file extension is typically missing. Hence we fallback to the path
    # without suffix. This method is assuming that we have no files with same path without suffix in
    # the dataset. E.g. /root/my_video.mp4 and /root/my_video.mov will not be present in the dataset
    # at the same time.
    # The keys are the stored `file_path_abs` values, also of videos that an earlier run added.
    path_without_suffix_to_video_path = {
        _without_suffix(path=video_path): video_path
        for video_path in map(path_utils.normalize_path_root, video_paths_labelformat)
    }
    # The annotation collection is a child of the frames collection.
    frames_collection_id = transport.collections.get_or_create_child(
        collection_id=collection_id, sample_type=SampleType.VIDEO_FRAME, name=None
    )
    annotation_collection = transport.collections.get_by_name(
        name=SampleType.ANNOTATION.value.lower(), parent_collection_id=frames_collection_id
    )
    annotation_collection_id = (
        None if annotation_collection is None else annotation_collection.collection_id
    )

    label_map = labelformat_helpers.create_label_map(
        root_collection_id=collection_id,
        input_labels=input_labels,
    )

    # The input yields one label per video, so the video count is the total of the progress bar.
    num_labels = sum(1 for _ in input_labels.get_videos())
    for video_annotation_raw in tqdm(
        input_labels.get_labels(),
        desc="Adding video annotations",
        unit=" videos",
        total=num_labels,
    ):
        video_annotation: VideoInstanceSegmentationTrack | VideoObjectDetectionTrack = (
            video_annotation_raw  # type: ignore[assignment]
        )
        video_annotation_filename = video_annotation.video.filename
        video_path_without_suffix = _without_suffix(
            path=posixpath.join(root_path, video_annotation_filename)
        )
        video_path = path_without_suffix_to_video_path.get(video_path_without_suffix)
        if video_path is None:
            logger.warning(
                f"Skipping annotations for video '{video_annotation_filename}': "
                "the video is beyond the limit."
            )
            continue
        frame_number_to_id = _get_frame_number_to_id(
            frames_collection_id=frames_collection_id, video_path=video_path
        )
        if not frame_number_to_id:
            # The per-run report records the video as missing or broken.
            logger.warning(
                f"Skipping annotations for video '{video_annotation_filename}': "
                "no matching loaded video found."
            )
            continue

        is_created = video_path in created_video_path_to_id
        existing_annotations = (
            []
            if is_created
            else _get_existing_annotations(
                frame_ids=list(frame_number_to_id.values()),
                annotation_collection_id=annotation_collection_id,
            )
        )
        if video_annotation.video.number_of_frames != len(frame_number_to_id):
            message = (
                f"Number of frames in annotation ({video_annotation.video.number_of_frames}) "
                f"does not match number of frames in video ({len(frame_number_to_id)}) "
                f"for video {Path(video_path).name}"
            )
            if is_created:
                raise ValueError(message)
            # An earlier import can add the video with a different frame rate.
            logger.warning(f"Skipping annotations: {message}")
            continue

        object_track_map: dict[int, UUID] = {}
        try:
            object_track_map = _create_object_tracks(
                transport=transport,
                video_annotation=video_annotation,
                dataset_id=dataset_id,
                existing_annotations=existing_annotations,
            )
            annotations = _without_existing(
                annotations=_get_video_annotations_to_create(
                    frame_number_to_id=frame_number_to_id,
                    video_annotation=video_annotation,
                    label_map=label_map,
                    object_track_map=object_track_map,
                ),
                existing_annotations=existing_annotations,
            )
            if not annotations:
                logger.info(f"Skipping video '{video_annotation_filename}': no annotations to add.")
                continue
            transport.annotations.create(
                parent_collection_id=frames_collection_id,
                annotations=annotations,
                collection_name=None,
                covered_sample_ids=[],
            )
        except BaseException:
            # A second run creates new object tracks, so these tracks would stay empty.
            # The tracks of existing annotations are not empty, so they stay.
            _try_delete_empty_object_tracks(
                transport=transport, object_track_ids=list(object_track_map.values())
            )
            raise

    return created_sample_ids


def _should_keep_frame(decoded_index: int, target_fps: float | None, original_fps: float) -> bool:
    """Decide whether to keep a frame when subsampling to a lower frame rate.

    Frames are mapped to buckets of size ``original_fps / target_fps`` and the first
    frame of each bucket is kept, which yields frames spaced approximately at
    ``target_fps``. All frames are kept when no target fps is given, when the target
    is not lower than the source rate, or when the source rate is unknown.

    Args:
        decoded_index: The original index of the frame in the source video.
        target_fps: The desired target frame rate, or None to keep all frames.
        original_fps: The source video frame rate (0 if unknown).

    Returns:
        True if the frame should be persisted.
    """
    if target_fps is None or original_fps <= 0.0 or target_fps >= original_fps:
        return True
    if decoded_index == 0:
        return True
    return math.floor(decoded_index * target_fps / original_fps) != math.floor(
        (decoded_index - 1) * target_fps / original_fps
    )


def _create_video_frame_samples(
    context: FrameExtractionContext,
    reader: video_reader.VideoReader,
    target_fps: float | None = None,
) -> list[UUID]:
    """Create video frame samples for a video by parsing all frames.

    This function decodes all frames to extract metadata. When frame embedding is enabled,
    embeddings are generated from the decoded frames in the same pass.

    Args:
        context: Frame extraction context (session, dataset and parent video).
        reader: The selected video stream and its decoder.
        target_fps: Optional target frame rate for subsampling. If set and lower than the
            source frame rate, only a subset of frames is persisted; kept frames retain
            their original frame_number. If omitted, all frames are persisted.

    Returns:
        A list of UUIDs of the created video frame samples.
    """
    created_sample_ids: list[UUID] = []
    samples_to_create: list[VideoFrameCreate] = []
    pil_frames: list[Image.Image] = []
    video_stream = reader.stream

    # Get time base for converting PTS to seconds
    time_base = video_stream.time_base if video_stream.time_base else None
    original_fps = float(video_stream.average_rate) if video_stream.average_rate else 0.0

    def prepare_frame(
        decoded_index: int, frame: AVVideoFrame
    ) -> tuple[AVVideoFrame, Image.Image | None] | None:
        if not _should_keep_frame(
            decoded_index=decoded_index, target_fps=target_fps, original_fps=original_fps
        ):
            return None
        return frame, video_reader.to_rgb_image(frame=frame) if context.embed_frames else None

    for decoded_index, prepared in enumerate(reader.decode_with(convert=prepare_frame)):
        if prepared is None:
            continue
        frame, image = prepared

        # Get the presentation timestamp in seconds from the frame
        # Convert frame.pts from time base units to seconds
        if frame.pts is not None and time_base is not None:
            frame_timestamp_s = float(frame.pts * time_base)
        else:
            # Fallback to frame.time if pts or time_base is not available
            frame_timestamp_s = frame.time if frame.time is not None else -1.0

        sample = VideoFrameCreate(
            frame_number=decoded_index,
            frame_timestamp_s=frame_timestamp_s,
            frame_timestamp_pts=frame.pts if frame.pts is not None else -1,
            parent_sample_id=context.video_sample_id,
            rotation_deg=frame_decoding.get_frame_rotation_deg(frame=frame),
        )
        samples_to_create.append(sample)
        if image is not None:
            pil_frames.append(image)

        if len(samples_to_create) >= SAMPLE_BATCH_SIZE:
            created_sample_ids.extend(
                _flush_frame_batch(
                    context=context,
                    samples_to_create=samples_to_create,
                    pil_frames=pil_frames,
                )
            )
            samples_to_create = []
            pil_frames = []

    if samples_to_create:
        created_sample_ids.extend(
            _flush_frame_batch(
                context=context,
                samples_to_create=samples_to_create,
                pil_frames=pil_frames,
            )
        )

    return created_sample_ids


def _flush_frame_batch(
    context: FrameExtractionContext,
    samples_to_create: list[VideoFrameCreate],
    pil_frames: list[Image.Image],
) -> list[UUID]:
    """Persist a batch of frame samples and optionally embed them."""
    created_sample_ids = video_frame_resolver.create_many(
        session=context.session,
        samples=samples_to_create,
        collection_id=context.collection_id,
    )

    if context.embed_frames and pil_frames:
        embed_samples.embed_frame_samples(
            session=context.session,
            collection_id=context.collection_id,
            sample_ids=created_sample_ids,
            pil_frames=pil_frames,
        )

    return created_sample_ids


def _default_decode_threads() -> int:
    """Leave a CPU core free and cap the number of FFmpeg worker threads."""
    return max(1, min((os.cpu_count() or 1) - 1, 16))


def _resolve_video_paths_from_labelformat(
    input_labels: ObjectDetectionTrackInput | InstanceSegmentationTrackInput,
    root_path: str,
    video_paths: Iterable[str],
    limit: int | None = None,
) -> list[str]:
    """Collecting the available video paths for the videos referenced in the input_labels.

    If the full video name is provided in the input (e.g. movie.mp4), the path is used directly.
    If only the stem is provided, an available video with the stem in the video_paths is used.

    Args:
        input_labels: Input containing the required video file paths.
        root_path: The paths for the videos in input_labels are relative to this one.
        video_paths: An iterable of file paths to the videos to load.
        limit: Maximum number of videos to resolve. By default, all videos are resolved.

    Return:
        list of resolved video file paths
    """
    # Construct mappings between path without suffix and actual file path.
    video_path_without_suffix_to_path: dict[str, str] = {}
    for video_file in video_paths:
        file_path_without_suffix = _without_suffix(path=path_utils.normalize_path_root(video_file))
        if file_path_without_suffix in video_path_without_suffix_to_path:
            raise ValueError(
                f"Duplicate video path '{file_path_without_suffix}' found: "
                f"'{video_path_without_suffix_to_path[file_path_without_suffix]}' and "
                f"'{video_file}'."
            )
        video_path_without_suffix_to_path[file_path_without_suffix] = video_file

    # Construct the list of resolved video paths.
    video_paths = []
    for video_annotation in itertools.islice(input_labels.get_videos(), limit):
        filename = video_annotation.filename
        annotation_path = posixpath.join(root_path, filename)
        resolved_path: str | None
        if posixpath.splitext(filename)[1]:
            resolved_path = annotation_path
        else:
            resolved_path = video_path_without_suffix_to_path.get(
                _without_suffix(path=annotation_path)
            )
        if resolved_path is None:
            raise FileNotFoundError(f"No video file found for '{filename}'.")
        video_paths.append(resolved_path)
    return video_paths


def _without_suffix(path: str) -> str:
    """Return the path without its file extension."""
    return posixpath.splitext(path)[0]


def _get_frame_number_to_id(frames_collection_id: UUID, video_path: str) -> dict[int, UUID]:
    """Get the sample ID of each frame of a video by frame number.

    Args:
        frames_collection_id: The ID of the video frame collection.
        video_path: The stored `file_path_abs` of the video.
    """
    query_expr = query_expr_conversion.to_query_expr(
        match_expression=VideoFrameSampleField.parent_video.file_path_abs == video_path,
        sample_type=SampleType.VIDEO_FRAME,
    )
    pages = transport_query.iter_record_pages(
        collection_id=frames_collection_id,
        request=SampleQueryRequest(query_expr=query_expr),
        limit=None,
    )
    return {
        frame.frame_number: frame.sample_id
        for page in pages
        for frame in cast(list[VideoFrameSampleRecord], page)
    }


def _get_existing_annotations(
    frame_ids: Sequence[UUID], annotation_collection_id: UUID | None
) -> list[AnnotationView]:
    """Get the annotations of the frames in the annotation source."""
    if annotation_collection_id is None:
        return []
    return active_transport.get_transport().annotations.get_by_sample_ids_and_collection(
        sample_ids=frame_ids, annotation_collection_id=annotation_collection_id
    )


def _without_existing(
    annotations: Sequence[AnnotationCreate], existing_annotations: Sequence[AnnotationView]
) -> list[AnnotationCreate]:
    """Drop the annotations that an earlier run added.

    An annotation matches an existing one on the same frame and object track. An earlier run
    adds the annotations of a video in this order and stops at some point, so the first
    matches of each frame and track are the existing ones.
    """
    existing_counts = collections.Counter(
        (annotation.parent_sample_id, annotation.object_track_id)
        for annotation in existing_annotations
    )
    missing = []
    for annotation in annotations:
        key = (annotation.parent_sample_id, annotation.object_track_id)
        if existing_counts[key] > 0:
            existing_counts[key] -= 1
        else:
            missing.append(annotation)
    return missing


def _create_object_tracks(
    transport: StudioTransport,
    video_annotation: VideoInstanceSegmentationTrack | VideoObjectDetectionTrack,
    dataset_id: UUID,
    existing_annotations: Sequence[AnnotationView],
) -> dict[int, UUID]:
    """Create an object track for each tracked object in the video that has annotations.

    A track number that an existing annotation of the video uses keeps its object track.

    Args:
        transport: The transport that writes the object tracks.
        video_annotation: The labelformat video annotation containing objects.
        dataset_id: UUID of the dataset.
        existing_annotations: The annotations that an earlier run added to the video.

    Returns:
        Mapping from object index (position in video_annotation.objects) to the
        UUID of the object track. Objects without track ID or without annotations are not
        included in the mapping.
    """
    objects = cast(
        Sequence[SingleInstanceSegmentationTrack | SingleObjectDetectionTrack],
        video_annotation.objects,
    )
    existing_track_ids = {
        annotation.object_track_number: annotation.object_track_id
        for annotation in existing_annotations
        if annotation.object_track_id is not None
    }
    reused_tracks = {
        index: existing_track_ids[obj.object_track_id]
        for index, obj in enumerate(objects)
        if obj.object_track_id in existing_track_ids
    }
    # An object without annotations would get an empty track on each run.
    new_track_numbers = {
        index: obj.object_track_id
        for index, obj in enumerate(objects)
        if obj.object_track_id is not None
        and obj.object_track_id not in existing_track_ids
        and _has_annotations(obj)
    }
    new_track_ids = transport.annotations.create_object_tracks(
        tracks=[
            ObjectTrackCreate(object_track_number=number, dataset_id=dataset_id)
            for number in new_track_numbers.values()
        ]
    )
    return reused_tracks | dict(zip(new_track_numbers, new_track_ids, strict=True))


def _has_annotations(obj: SingleInstanceSegmentationTrack | SingleObjectDetectionTrack) -> bool:
    """Return True if the object has a box or segmentation on a frame."""
    shapes = obj.boxes if isinstance(obj, SingleObjectDetectionTrack) else obj.segmentations
    return any(shape is not None for shape in shapes)


def _get_video_annotations_to_create(
    frame_number_to_id: Mapping[int, UUID],
    video_annotation: VideoInstanceSegmentationTrack | VideoObjectDetectionTrack,
    label_map: Mapping[int, UUID],
    object_track_map: Mapping[int, UUID],
) -> list[AnnotationCreate]:
    """Get the annotations of a video for its frames."""
    if isinstance(video_annotation, VideoInstanceSegmentationTrack):
        return _process_video_annotations_segmentation_mask(
            frame_number_to_id=frame_number_to_id,
            video_annotation=video_annotation,
            label_map=label_map,
            object_track_map=object_track_map,
        )
    if isinstance(video_annotation, VideoObjectDetectionTrack):
        return _process_video_annotations_object_detection(
            frame_number_to_id=frame_number_to_id,
            video_annotation=video_annotation,
            label_map=label_map,
            object_track_map=object_track_map,
        )
    raise ValueError(f"Unsupported annotation type: {type(video_annotation)}")


def _try_delete_empty_object_tracks(
    transport: StudioTransport, object_track_ids: Sequence[UUID]
) -> None:
    """Delete the empty object tracks. Log a warning if this fails."""
    try:
        transport.annotations.delete_empty_object_tracks(object_track_ids=object_track_ids)
    except Exception:
        logger.warning("Could not delete the empty object tracks.", exc_info=True)


def _process_video_annotations_segmentation_mask(
    frame_number_to_id: Mapping[int, UUID],
    video_annotation: VideoInstanceSegmentationTrack,
    label_map: Mapping[int, UUID],
    object_track_map: Mapping[int, UUID],
) -> list[AnnotationCreate]:
    """Process instance segmentation annotations for a single video."""
    annotations = []
    skipped_polygons = 0
    for frame_number, frame_id in frame_number_to_id.items():
        for obj_idx, obj in enumerate(video_annotation.objects):
            segmentation = obj.segmentations[frame_number]
            if segmentation is not None:
                annotation = labelformat_helpers.get_instance_segmentation_annotation_create(
                    parent_sample_id=frame_id,
                    annotation_label_id=label_map[obj.category.id],
                    segmentation=segmentation,
                    object_track_id=object_track_map.get(obj_idx),
                )
                if annotation is None:
                    skipped_polygons += 1
                else:
                    annotations.append(annotation)
    labelformat_helpers.warn_skipped_polygons(count=skipped_polygons)
    return annotations


def _process_video_annotations_object_detection(
    frame_number_to_id: Mapping[int, UUID],
    video_annotation: VideoObjectDetectionTrack,
    label_map: Mapping[int, UUID],
    object_track_map: Mapping[int, UUID],
) -> list[AnnotationCreate]:
    """Process object detection annotations for a single video."""
    annotations = []
    for frame_number, frame_id in frame_number_to_id.items():
        for obj_idx, obj in enumerate(video_annotation.objects):
            box = obj.boxes[frame_number]
            if box is not None:
                annotation = labelformat_helpers.get_object_detection_annotation_create(
                    parent_sample_id=frame_id,
                    annotation_label_id=label_map[obj.category.id],
                    box=box,
                    object_track_id=object_track_map.get(obj_idx),
                )
                annotations.append(annotation)
    return annotations
