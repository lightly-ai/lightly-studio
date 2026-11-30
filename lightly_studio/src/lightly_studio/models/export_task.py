"""The export task of the export transport and the body of the v1 export route."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, Field

from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.sample_query import SampleQueryRequest


class ExportTask(BaseModel):
    """An export to write.

    Attributes:
        export_format: The format of the export.
        output_path: The file or folder to write. The format sets which one.
        annotation_collection_id: The annotation collection to export. None exports all.
    """

    export_format: ExportFormat
    output_path: Path
    annotation_collection_id: UUID | None


class ExportSamplesBody(BaseModel):
    """The body of a request to export the samples of a collection.

    Attributes:
        request: The filter, the sort and the offset of the samples to export. The `cursor`
            and the `limit` of the request are not used.
        limit: The maximum number of samples to export. None exports all.
        export_format: The format of the export.
        annotation_collection_id: The annotation collection to export. None exports all.
    """

    request: SampleQueryRequest
    limit: int | None = Field(default=None, ge=0)
    export_format: ExportFormat
    annotation_collection_id: UUID | None = None
