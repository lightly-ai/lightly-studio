"""The bodies of the v1 routes that start ingestion jobs.

The input of an ingestion job is the JSON body of its route, with the key `collection_id` added.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.matching import BuiltInMatch
from lightly_studio.models.image import ImageCreate


class AddImagesFromPathBody(BaseModel):
    """The body of a request to add the raw images from a path to a collection.

    The job checks the options as local mode does, so that the client gets the same errors.

    Attributes:
        path: A file, a folder, a glob pattern or a cloud URI that the server can read.
        allowed_extensions: The file extensions to add. None uses the default image extensions.
        embed: If True, compute embeddings for the images.
        tag_depth: The number of folder levels below `path` to tag the images by.
        limit: The maximum number of images to add. None adds all.
    """

    model_config = ConfigDict(extra="forbid")

    path: str
    allowed_extensions: Sequence[str] | None = None
    embed: bool = True
    tag_depth: int = 0
    limit: int | None = None


class AddImagesBody(BaseModel):
    """The body of a request to add images with known dimensions to a collection.

    Attributes:
        images: The images to add. Each path must be on the server or in a cloud bucket.
    """

    model_config = ConfigDict(extra="forbid")

    images: Sequence[ImageCreate]


class AddVideosFromPathBody(BaseModel):
    """The body of a request to add the raw videos from a path to a collection.

    The job checks the options as local mode does, so that the client gets the same errors.

    Attributes:
        path: A file, a folder, a glob pattern or a cloud URI that the server can read.
        allowed_extensions: The file extensions to add. None uses the default video extensions.
        num_decode_threads: The number of CPU decode threads. None uses the server default.
        embed: If True, compute embeddings for the videos.
        embed_frames: If True, compute embeddings for the video frames.
        target_fps: The frame rate to keep frames at. None keeps all frames.
        limit: The maximum number of videos to add. None adds all.
        use_hardware_decoder: If True, try hardware decoding on the server.
    """

    model_config = ConfigDict(extra="forbid")

    path: str
    allowed_extensions: Sequence[str] | None = None
    num_decode_threads: int | None = None
    embed: bool = True
    embed_frames: bool = True
    target_fps: float | None = None
    limit: int | None = None
    use_hardware_decoder: bool = True


class AddVideosBody(BaseModel):
    """The body of a request to add videos from a list of file paths to a collection.

    Attributes:
        paths: The video files to add. Each path must be on the server or in a cloud bucket.
        embed_frames: If True, compute embeddings for the video frames.
        target_fps: The frame rate to keep frames at. None keeps all frames.
    """

    model_config = ConfigDict(extra="forbid")

    paths: Sequence[str]
    embed_frames: bool
    target_fps: float | None = None


class AddMcapsFromPathBody(BaseModel):
    """The body of a request to index the MCAP recordings under a path into an MCAP dataset.

    The job checks the options as local mode does, so that the client gets the same errors.

    Attributes:
        path: A file, a folder, a glob pattern or a cloud URI that the server can read.
        sync_component: The name of the component whose messages are the ticks.
        components: The specs the recordings are read through.
        sync_rule: Selects the message of each component that pairs with a tick.
        limit: The maximum number of recordings to index. None indexes all.
        reference_frame_ids: The coordinate frames shown in the viewer, in menu order.
        embed: If True, compute embeddings for the new sequences.
    """

    model_config = ConfigDict(extra="forbid")

    path: str
    sync_component: str
    components: Sequence[McapComponentSpec]
    sync_rule: BuiltInMatch
    limit: int | None = None
    reference_frame_ids: Sequence[str] | None = None
    embed: bool = True


class EmbedSamplesBody(BaseModel):
    """The body of a request to compute embeddings for samples of a collection.

    Attributes:
        sample_ids: The samples to embed.
    """

    model_config = ConfigDict(extra="forbid")

    sample_ids: Sequence[UUID]


class EmbedAnnotationsBody(BaseModel):
    """The body of a request to compute embeddings for the annotations of an annotation source.

    It has no fields. The collection in the path is the annotation source.
    """

    model_config = ConfigDict(extra="forbid")
