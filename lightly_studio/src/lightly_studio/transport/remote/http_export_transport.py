"""Export transport that calls the v1 REST API."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path
from uuid import UUID

import httpx

from lightly_studio.dataset import media_path
from lightly_studio.errors import ExportError
from lightly_studio.export import mcap_scene_update_export
from lightly_studio.models.export_task import (
    ExportMcapAnnotationsBody,
    ExportMcapAnnotationsResult,
    ExportSamplesBody,
    ExportTask,
)
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.transport.remote import http_job, http_requests
from lightly_studio.transport.remote.http_job import JobFailedError

_ZIP_MEDIA_TYPE = "application/zip"
_EXPORT_ERROR_PREFIX = f"{ExportError.__name__}: "
# The server writes the full export before it responds, so the read has no time limit.
_EXPORT_TIMEOUT = httpx.Timeout(timeout=5.0, read=None)


class HttpExportTransport:
    """Implements `ExportTransport` over HTTP.

    The server writes the export, and the client downloads it to the output path. The download
    goes to the disk in parts, so a large export does not fill the memory.
    """

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def export(
        self, collection_id: UUID, request: SampleQueryRequest, limit: int | None, task: ExportTask
    ) -> None:
        """Export the image samples of a collection to a file or folder on the local machine.

        Raises:
            ValueError: If the server rejects the export with status 400 or 422.
            httpx.HTTPStatusError: If the server fails, or the collection does not exist.
        """
        task.output_path.parent.mkdir(parents=True, exist_ok=True)
        body = ExportSamplesBody(
            request=request,
            limit=limit,
            export_format=task.export_format,
            annotation_collection_id=task.annotation_collection_id,
            image_extension=task.image_extension,
        )
        path = f"/collections/{collection_id}/exports"
        created = http_requests.post(
            client=self._client,
            path=path,
            body=body.model_dump(mode="json"),
            timeout=_EXPORT_TIMEOUT,
        )
        self._download(path=f"{path}/{created['export_key']}", output_path=task.output_path)

    def export_mcap_annotations(
        self, collection_id: UUID, body: ExportMcapAnnotationsBody
    ) -> list[str]:
        """Export on the server. A local `output_dir` gets the files from a download.

        Raises:
            ValueError: If `output_dir` is None, or the job input is not valid.
            ExportError: If the files cannot be written or uploaded.
            JobFailedError: If the job fails for a different reason.
        """
        if body.output_dir is None:
            raise ValueError("output_dir must not be None.")
        if media_path.is_in_cloud(path=body.output_dir):
            return self._run_mcap_annotation_export(collection_id=collection_id, body=body).uris
        result = self._run_mcap_annotation_export(
            collection_id=collection_id, body=body.model_copy(update={"output_dir": None})
        )
        with tempfile.TemporaryDirectory() as download_dir:
            folder = Path(download_dir) / "export"
            self._download(
                path=f"/collections/{collection_id}/exports/{result.export_key}",
                output_path=folder,
            )
            return mcap_scene_update_export.upload(
                local_paths=[folder / file_name for file_name in result.uris],
                output_dir=body.output_dir,
            )

    def _run_mcap_annotation_export(
        self, collection_id: UUID, body: ExportMcapAnnotationsBody
    ) -> ExportMcapAnnotationsResult:
        try:
            result = http_job.run_job(
                client=self._client,
                path=f"/collections/{collection_id}/annotations:exportMcap",
                body=body,
            )
        except JobFailedError as error:
            # The job runner adds the name of the error type to the message.
            message = str(error)
            if message.startswith(_EXPORT_ERROR_PREFIX):
                raise ExportError(message.removeprefix(_EXPORT_ERROR_PREFIX)) from error
            raise
        return ExportMcapAnnotationsResult.model_validate(result)

    def _download(self, path: str, output_path: Path) -> None:
        """Download a file to the output path, or a zip file of a folder into the output path."""
        with http_requests.stream(
            client=self._client, path=path, timeout=_EXPORT_TIMEOUT
        ) as response:
            if response.headers.get("content-type") != _ZIP_MEDIA_TYPE:
                _write_body(response=response, output_file=output_path)
                return
            # A folder next to the output, because the system temporary folder can be small.
            with tempfile.TemporaryDirectory(dir=output_path.parent) as download_dir:
                archive = Path(download_dir) / "export.zip"
                _write_body(response=response, output_file=archive)
                _extract_folder(archive=archive, output_folder=output_path)


def _write_body(response: httpx.Response, output_file: Path) -> None:
    with output_file.open("wb") as file:
        for chunk in response.iter_bytes():
            file.write(chunk)


def _extract_folder(archive: Path, output_folder: Path) -> None:
    """Extract the folder at the root of a zip file into the output folder, through a temp folder.

    Raises:
        ValueError: If the zip file does not have exactly one folder at its root.
    """
    extract_dir = archive.parent / "extracted"
    with zipfile.ZipFile(archive) as zip_file:
        zip_file.extractall(extract_dir)
    root_entries = list(extract_dir.iterdir())
    if len(root_entries) != 1:
        raise ValueError("The export archive must have one root folder.")
    shutil.copytree(root_entries[0], output_folder, dirs_exist_ok=True)
