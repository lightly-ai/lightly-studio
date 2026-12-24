"""The bodies of the v1 route that adds group samples to a group collection."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from lightly_studio.core.image.create_image import CreateImage
from lightly_studio.core.mcap.create_mcap import CreateMcap
from lightly_studio.core.video.create_video import CreateVideo


class ImageComponentSample(BaseModel):
    """An image sample to create in an image component."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["image"] = "image"
    """The discriminator that tells the component samples apart."""
    sample: CreateImage
    """The image sample to create."""


class VideoComponentSample(BaseModel):
    """A video sample to create in a video component."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["video"] = "video"
    """The discriminator that tells the component samples apart."""
    sample: CreateVideo
    """The video sample to create."""


class McapComponentSample(BaseModel):
    """An MCAP sample to create in an MCAP component."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["mcap"] = "mcap"
    """The discriminator that tells the component samples apart."""
    sample: CreateMcap
    """The MCAP sample to create."""


# `kind` tells the samples apart, because an image and a video both have only a required path.
ComponentSample = Annotated[
    ImageComponentSample | VideoComponentSample | McapComponentSample, Field(discriminator="kind")
]


class GroupSamplesAddRequest(BaseModel):
    """Request body to add group samples to a group collection."""

    model_config = ConfigDict(extra="forbid")

    groups: list[dict[str, ComponentSample]]
    """For each group, the component names and the sample to create in each component."""


class GroupSamplesAddResponse(BaseModel):
    """Response body with the IDs of the new group samples, in the order of the request."""

    group_sample_ids: list[UUID]
    """The IDs of the new group samples."""
