"""Conversion of samples to the component samples of requests to add group samples."""

from __future__ import annotations

import dataclasses

from lightly_studio.core import path_utils
from lightly_studio.core.create_sample import CreateSample
from lightly_studio.core.image.create_image import CreateImage
from lightly_studio.core.mcap.create_mcap import CreateMcap
from lightly_studio.core.video.create_video import CreateVideo
from lightly_studio.models.group_requests import (
    ComponentSample,
    ImageComponentSample,
    McapComponentSample,
    VideoComponentSample,
)


def to_component_sample(create_sample: CreateSample) -> ComponentSample:
    """Convert a sample to the component sample of a request to add group samples.

    The server can have another working directory, so a local path becomes an absolute path.

    Raises:
        ValueError: If the type of the sample is not exactly `CreateImage`, `CreateVideo` or
            `CreateMcap`.
    """
    # An exact type check rejects a subclass, because the server cannot run its overrides.
    if type(create_sample) is CreateImage:
        path = path_utils.normalize_path_root(path=create_sample.path)
        return ImageComponentSample(sample=dataclasses.replace(create_sample, path=path))
    if type(create_sample) is CreateVideo:
        path = path_utils.normalize_path_root(path=create_sample.path)
        return VideoComponentSample(sample=dataclasses.replace(create_sample, path=path))
    if type(create_sample) is CreateMcap:
        return McapComponentSample(sample=create_sample)
    raise ValueError(
        f"A sample of type '{type(create_sample).__name__}' cannot be sent to the server. "
        "Use CreateImage, CreateVideo or CreateMcap."
    )
