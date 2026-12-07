"""Labelers and results of auto-labeling, which labels many samples in a background job.

The module does not import the filters, so the Python API can import it early.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

import pydantic
from pydantic import BaseModel, StringConstraints

from lightly_studio.models.assisted_labeling import (
    DEFAULT_MAX_INSTANCES,
    DEFAULT_MODEL_THRESHOLD,
    MAX_INSTANCES_LIMIT,
    MAX_INSTANCES_TEXT_PROMPT_LENGTH,
    MAX_MODEL_ID_LENGTH,
)

MAX_TEXT_PROMPTS = 50

Threshold = Annotated[float, pydantic.Field(ge=0, le=1, allow_inf_nan=False)]
TextPrompt = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=MAX_INSTANCES_TEXT_PROMPT_LENGTH
    ),
]


class ModelLabeler(BaseModel):
    """Labels the samples with a registered labeling model.

    Attributes:
        model_id: ID of the labeling model.
        threshold: Minimum confidence score of an annotation.
        class_names: Annotation classes to keep. None keeps all classes of the model.
    """

    kind: Literal["model"] = "model"
    model_id: Annotated[str, StringConstraints(min_length=1, max_length=MAX_MODEL_ID_LENGTH)]
    threshold: Threshold = DEFAULT_MODEL_THRESHOLD
    class_names: list[str] | None = pydantic.Field(default=None, min_length=1)


class Sam3Labeler(BaseModel):
    """Labels the samples with SAM3 and one text prompt for each annotation class.

    Attributes:
        prompts: The text prompts. Each prompt is also the annotation class of its results.
        threshold: Minimum confidence score of an annotation.
        max_instances: Maximum number of annotations for each prompt and sample.
        boxes_only: True saves bounding boxes, False saves segmentation masks.
    """

    kind: Literal["sam3"] = "sam3"
    prompts: list[TextPrompt] = pydantic.Field(min_length=1, max_length=MAX_TEXT_PROMPTS)
    threshold: Threshold = DEFAULT_MODEL_THRESHOLD
    max_instances: int = pydantic.Field(default=DEFAULT_MAX_INSTANCES, ge=1, le=MAX_INSTANCES_LIMIT)
    boxes_only: bool = False


Labeler = Annotated[ModelLabeler | Sam3Labeler, pydantic.Field(discriminator="kind")]


class AutoLabelEstimate(BaseModel):
    """The number of samples that an auto-labeling request labels.

    Attributes:
        matched_samples: The samples that match the filter.
        skipped_samples: The matching samples that the annotation source already covers.
        samples_to_label: The matching samples that the request labels.
    """

    matched_samples: int
    skipped_samples: int
    samples_to_label: int


class AutoLabelJobView(BaseModel):
    """The background job that labels the samples.

    Attributes:
        job_id: The ID of the job. Get its state from `GET /api/v1/jobs/{job_id}`.
    """

    job_id: UUID


class AutoLabelResult(BaseModel):
    """The result of an auto-labeling job.

    Attributes:
        labeled_samples: The samples that the job labeled, also the samples without results.
        failed_samples: The samples that the model could not label. They stay uncovered,
            so a new run with the same annotation source tries them again.
        skipped_samples: The samples that the annotation source already covered.
        created_annotations: The number of new annotations.
    """

    labeled_samples: int
    failed_samples: int
    skipped_samples: int
    created_annotations: int
