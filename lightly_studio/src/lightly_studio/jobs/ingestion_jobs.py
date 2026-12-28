"""Background jobs that add samples to a collection with the code of local mode.

The input of each job is the body of its v1 route with the key `collection_id` added.
"""

from __future__ import annotations

from pydantic import JsonValue

from lightly_studio.database import db_manager
from lightly_studio.dataset import fsspec_lister, media_path
from lightly_studio.jobs import job_function
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.ingestion_job import (
    AddImagesBody,
    AddImagesFromPathBody,
    AddMcapsFromPathBody,
    AddVideosBody,
    AddVideosFromPathBody,
    EmbedSamplesBody,
)
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport

ADD_IMAGES_FROM_PATH = "add_images_from_path"
ADD_VIDEOS_FROM_PATH = "add_videos_from_path"
ADD_MCAPS_FROM_PATH = "add_mcaps_from_path"
ADD_IMAGES = "add_images"
ADD_VIDEOS = "add_videos"
EMBED_IMAGES = "embed_images"
EMBED_VIDEOS = "embed_videos"
EMBED_ANNOTATIONS = "embed_annotations"


def add_images_from_path(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Add the raw images from a path to a collection. Return None.

    Raises:
        ValueError: If the options are not valid, or the path does not exist or is not on the
            server or in a cloud bucket.
        AllInputFilesFailedError: If every image in the path is missing or broken.
    """
    body = job_function.parse_body(body_class=AddImagesFromPathBody, job_input=job_input)
    _check_path(path=body.path)
    with db_manager.session() as session:
        LocalIngestionTransport(session=session).add_images_from_path(
            collection_id=job_function.get_collection_id(job_input=job_input),
            path=body.path,
            allowed_extensions=body.allowed_extensions,
            embed=body.embed,
            tag_depth=body.tag_depth,
            limit=body.limit,
        )
    return None


def add_videos_from_path(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Add the raw videos from a path to a collection. Return None.

    Raises:
        ValueError: If the options are not valid, or the path does not exist or is not on the
            server or in a cloud bucket.
    """
    body = job_function.parse_body(body_class=AddVideosFromPathBody, job_input=job_input)
    _check_path(path=body.path)
    # FFmpeg also decodes some text files, so this check keeps other files out of the media routes.
    for extension in body.allowed_extensions or ():
        if extension.lower() not in media_path.VIDEO_EXTENSIONS:
            raise ValueError(f"Not a video file extension: '{extension}'")
    with db_manager.session() as session:
        LocalIngestionTransport(session=session).add_videos_from_path(
            collection_id=job_function.get_collection_id(job_input=job_input),
            path=body.path,
            allowed_extensions=body.allowed_extensions,
            num_decode_threads=body.num_decode_threads,
            embed=body.embed,
            embed_frames=body.embed_frames,
            target_fps=body.target_fps,
            limit=body.limit,
            use_hardware_decoder=body.use_hardware_decoder,
        )
    return None


def add_mcaps_from_path(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Index the MCAP recordings under a path into an MCAP dataset. Return None.

    Raises:
        ValueError: If the options are not valid, do not match the dataset, or the path does not
            exist or is not on the server or in a cloud bucket.
        AllInputFilesFailedError: If every recording under the path failed.
    """
    body = job_function.parse_body(body_class=AddMcapsFromPathBody, job_input=job_input)
    _check_path(path=body.path)
    with db_manager.session() as session:
        LocalIngestionTransport(session=session).add_mcaps_from_path(
            collection_id=job_function.get_collection_id(job_input=job_input),
            path=body.path,
            sync_component=body.sync_component,
            components=body.components,
            sync_rule=body.sync_rule,
            limit=body.limit,
            reference_frame_ids=body.reference_frame_ids,
            embed=body.embed,
        )
    return None


def add_images(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Add images with known dimensions to a collection. Return the JSON of `AddImagesResult`.

    Raises:
        ValueError: If a path is not an image file on the server or in a cloud bucket.
    """
    body = job_function.parse_body(body_class=AddImagesBody, job_input=job_input)
    # The files are not opened, so this check keeps other files out of the media routes.
    for index, image in enumerate(body.images):
        if not media_path.is_media_file(
            path=image.file_path_abs, extensions=fsspec_lister.IMAGE_EXTENSIONS
        ):
            # The logs and the job status get the error. A path can contain credentials.
            raise ValueError(
                f"The file at index {index} is not an image on the server or in a cloud bucket."
            )
    with db_manager.session() as session:
        result = LocalIngestionTransport(session=session).add_images(
            collection_id=job_function.get_collection_id(job_input=job_input), images=body.images
        )
    return result.model_dump(mode="json")


def add_videos(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Add videos from a list of file paths to a collection.

    Return the sample ID of each new video as a string, by its file path.

    Raises:
        ValueError: If the options are not valid, or a path is not a video file on the server or
            in a cloud bucket.
    """
    body = job_function.parse_body(body_class=AddVideosBody, job_input=job_input)
    # FFmpeg also decodes some text files, so this check keeps other files out of the media routes.
    for index, path in enumerate(body.paths):
        if not media_path.is_media_file(path=path, extensions=media_path.VIDEO_EXTENSIONS):
            # The logs and the job status get the error. A path can contain credentials.
            raise ValueError(
                f"The file at index {index} is not a video on the server or in a cloud bucket."
            )
    with db_manager.session() as session:
        video_path_to_id = LocalIngestionTransport(session=session).add_videos(
            collection_id=job_function.get_collection_id(job_input=job_input),
            paths=body.paths,
            embed_frames=body.embed_frames,
            target_fps=body.target_fps,
        )
    return {path: str(sample_id) for path, sample_id in video_path_to_id.items()}


def embed_images(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Compute embeddings for images and for the images of the collection without one.

    Return None.
    """
    body = job_function.parse_body(body_class=EmbedSamplesBody, job_input=job_input)
    with db_manager.session() as session:
        LocalIngestionTransport(session=session).embed_images(
            collection_id=job_function.get_collection_id(job_input=job_input),
            sample_ids=body.sample_ids,
        )
    return None


def embed_videos(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Compute embeddings for videos and for the videos without one of the default model.

    Return None.
    """
    body = job_function.parse_body(body_class=EmbedSamplesBody, job_input=job_input)
    with db_manager.session() as session:
        LocalIngestionTransport(session=session).embed_videos(
            collection_id=job_function.get_collection_id(job_input=job_input),
            sample_ids=body.sample_ids,
        )
    return None


def embed_annotations(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Compute embeddings for the annotations of an annotation source without one.

    Return None.
    """
    with db_manager.session() as session:
        LocalIngestionTransport(session=session).embed_annotations(
            collection_id=job_function.get_collection_id(job_input=job_input)
        )
    return None


def _check_path(path: str) -> None:
    # The server opens the path again for each view. An HTTP server can then redirect to an
    # internal address.
    if not media_path.is_on_server_or_in_cloud(path=path):
        # The logs and the job status get the error. A path can contain credentials.
        raise ValueError("The path is not on the server or in a cloud bucket.")
