"""The background job that auto-labels the samples of a collection."""

from __future__ import annotations

from pydantic import JsonValue

from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.auto_label_request import AutoLabelRequest
from lightly_studio.services import auto_label_service

AUTO_LABEL_JOB_NAME = "auto_label"


def auto_label_job(job_input: JobInput, report_progress: ProgressCallback, /) -> JsonValue:
    """Label the samples of an `AutoLabelRequest` and return the `AutoLabelResult` as JSON.

    Raises:
        ValidationError: If the job input is not an `AutoLabelRequest`.
    """
    request = AutoLabelRequest.model_validate(job_input)
    result = auto_label_service.run_auto_label(request=request, report_progress=report_progress)
    return result.model_dump(mode="json")
