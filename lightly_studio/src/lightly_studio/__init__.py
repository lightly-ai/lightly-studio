# Set up logging before importing any other modules.
# Add noqa to silence unused import and unsorted imports linter warnings.
from . import setup_logging  # noqa: F401 I001

# Initialize the analytics tracker at package import so events before GUI startup are captured.
from lightly_studio.analytics import tracking  # noqa: F401

# Import db_manager for SQLModel to discover db models.
from lightly_studio.database import db_manager  # noqa: F401

# Import utils to expose utility functions at the package level.
from lightly_studio import utils  # noqa: F401

from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.core.video.video_frame_dataset import VideoFrameDataset
from lightly_studio.core.video.video_frame_sample import VideoFrameSample
from lightly_studio.core.group.group_dataset import GroupDataset
from lightly_studio.core.annotation_file_task import AnnotationFileTask
from lightly_studio.core.annotation_attributes import SingleChoiceAttribute
from lightly_studio.core.image.create_image import CreateImage
from lightly_studio.core.mcap.create_mcap import CreateMcap
from lightly_studio.core.mcap import matching
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.mcap_dataset import McapDataset
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.core.video.create_video import CreateVideo
from lightly_studio.core.start_gui import (
    start_gui,
    start_gui_background,
    stop_gui_background,
)
from lightly_studio_serve.labeling import LabelingModel, ModelTask, PredictedAnnotation
from lightly_studio_serve.types import (
    EmbeddingResult,
    EmbeddingSpaceSpec,
    ImageCrop,
)
from lightly_studio.assisted_labeling.public_api import (
    register_labeling_model,
    register_remote_labeling_model,
)
from lightly_studio.embed.public_api import register_default_embedder, register_remote_embedder
from lightly_studio.models.collection import SampleType
from lightly_studio.enterprise import connect
from lightly_studio.core.lightly_train_helpers.generate_train_script import lt_train_script


# TODO (Jonas 08/25): This will be removed as soon as the new interface is used in the examples
from lightly_studio.models.annotation.annotation_base import AnnotationType

__all__ = [
    "AnnotationFileTask",
    "AnnotationType",
    "CreateImage",
    "CreateMcap",
    "CreateVideo",
    "EmbeddingResult",
    "EmbeddingSpaceSpec",
    "GroupDataset",
    "ImageCrop",
    "ImageDataset",
    "LabelingModel",
    "McapComponentSpec",
    "McapDataType",
    "McapDataset",
    "ModelTask",
    "PredictedAnnotation",
    "SampleType",
    "SingleChoiceAttribute",
    "VideoDataset",
    "VideoFrameDataset",
    "VideoFrameSample",
    "connect",
    "lt_train_script",
    "matching",
    "register_default_embedder",
    "register_labeling_model",
    "register_remote_embedder",
    "register_remote_labeling_model",
    "start_gui",
    "start_gui_background",
    "stop_gui_background",
]
