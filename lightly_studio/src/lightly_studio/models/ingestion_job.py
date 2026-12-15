"""The bodies of the v1 routes that start ingestion jobs.

The input of an ingestion job is the JSON body of its route, with the key `collection_id` added.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel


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

    path: str
    allowed_extensions: Sequence[str] | None = None
    embed: bool = True
    tag_depth: int = 0
    limit: int | None = None
