"""The request of auto-labeling, which labels many samples in a background job."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from lightly_studio.models.auto_label import Labeler
from lightly_studio.plugins.operator_context import AnyFilter

MAX_ANNOTATION_SOURCE_LENGTH = 200


class AutoLabelRequest(BaseModel):
    """Request to label the matching samples of a collection.

    Attributes:
        collection_id: The collection of the samples. It must have images or video frames.
        context_filter: The filter of the samples. None selects all samples.
        annotation_source: The annotation source of the new annotations. If it exists, the
            samples that it already covers are skipped, unless `relabel` is True.
        labeler: The model that labels the samples.
        relabel: True labels the covered samples again and replaces their annotations in the
            annotation source.
    """

    collection_id: UUID
    context_filter: AnyFilter | None = None
    annotation_source: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_ANNOTATION_SOURCE_LENGTH
        ),
    ]
    labeler: Labeler
    relabel: bool = False
