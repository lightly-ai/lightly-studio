"""Models to validate annotations and report the problems."""

from __future__ import annotations

from uuid import UUID

import pydantic
from pydantic import BaseModel

from lightly_studio.models.request_model import RequestModel
from lightly_studio.models.sample_query import SampleQueryRequest


class BoxIssue(BaseModel):
    """A single flagged object-detection box.

    Attributes:
        sample_id: ID of the image the box belongs to.
        annotation_id: ID of the flagged annotation.
    """

    sample_id: UUID
    annotation_id: UUID


class ValidationReport(BaseModel):
    """Integrity problems found in a dataset's object-detection annotations.

    Attributes:
        degenerate_boxes: Boxes with a non-positive width or height.
        out_of_bounds_boxes: Boxes that extend past the image bounds.
    """

    degenerate_boxes: list[BoxIssue]
    out_of_bounds_boxes: list[BoxIssue]


class ValidateAnnotationsBody(RequestModel):
    """The body of a request to validate the annotations of the matching image samples.

    Attributes:
        request: The filter, the sort and the offset of the samples to check. The `cursor` and
            the `limit` of the request are not used.
        limit: The maximum number of samples to check. None checks all.
        annotation_source: The name of the annotation source to check.
    """

    request: SampleQueryRequest
    limit: int | None = pydantic.Field(default=None, ge=0)
    annotation_source: str
