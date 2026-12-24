"""The export task of the export transport and the body of the v1 export route."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.sample_query import SampleQueryRequest


class ExportTask(BaseModel):
    """An export to write.

    Attributes:
        export_format: The format of the export.
        output_path: The file or folder to write. The format sets which one.
        annotation_collection_id: The annotation collection to export. None exports all.
        image_extension: The file extension of the video frame images, for example ".png".
    """

    export_format: ExportFormat
    output_path: Path
    annotation_collection_id: UUID | None
    image_extension: str = ".png"


class ExportSamplesBody(BaseModel):
    """The body of a request to export the samples of a collection.

    Attributes:
        request: The filter, the sort and the offset of the samples to export. The `cursor`
            and the `limit` of the request are not used.
        limit: The maximum number of samples to export. None exports all.
        export_format: The format of the export.
        annotation_collection_id: The annotation collection to export. None exports all.
        image_extension: The file extension of the video frame images, for example ".png".
    """

    model_config = ConfigDict(extra="forbid")

    request: SampleQueryRequest
    limit: int | None = Field(default=None, ge=0)
    export_format: ExportFormat
    annotation_collection_id: UUID | None = None
    image_extension: str = ".png"


class ExportMcapAnnotationsBody(BaseModel):
    """The arguments of `McapDataset.export_annotations_to_folder` to export cuboids.

    Attributes:
        sequence_ids: The sequences to export. The files are in this order.
        annotation_source: The name of the annotation source of the cuboids.
        target_frame_id: The coordinate frame of the cuboids. None selects a shared frame.
        topic: The MCAP topic of the SceneUpdate messages.
        suffix: The suffix of the file names.
        output_dir: The folder for the files. None keeps the files on the server for a download.
    """

    model_config = ConfigDict(extra="forbid")

    sequence_ids: list[UUID]
    annotation_source: str
    target_frame_id: str | None = None
    topic: str
    suffix: str
    output_dir: str | None = None


class ExportMcapAnnotationsResult(BaseModel):
    """The result of a job that exports cuboids as SceneUpdate annotation MCAPs.

    Attributes:
        uris: The URIs of the files in sequence order, or the file names in the download.
        export_key: The key to download the files with. None if the files are in `output_dir`.
    """

    uris: list[str]
    export_key: UUID | None = None
