"""Background jobs that add samples to a collection with the code of local mode.

The input of each job is the body of its v1 route with the key `collection_id` added.
"""

from __future__ import annotations

from pydantic import JsonValue

from lightly_studio.database import db_manager
from lightly_studio.jobs import job_function
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.ingestion_job import (
    AddImagesFromPathBody,
    AddMcapsFromPathBody,
    AddVideosFromPathBody,
)
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport

ADD_IMAGES_FROM_PATH = "add_images_from_path"
ADD_VIDEOS_FROM_PATH = "add_videos_from_path"
ADD_MCAPS_FROM_PATH = "add_mcaps_from_path"


def add_images_from_path(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Add the raw images from a path to a collection. Return None.

    Raises:
        ValueError: If the options are not valid or the path does not exist.
        AllInputFilesFailedError: If every image in the path is missing or broken.
    """
    body = AddImagesFromPathBody.model_validate(job_input)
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
        ValueError: If the options are not valid or the path does not exist.
    """
    body = AddVideosFromPathBody.model_validate(job_input)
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
            exist.
        AllInputFilesFailedError: If every recording under the path failed.
    """
    body = AddMcapsFromPathBody.model_validate(job_input)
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
