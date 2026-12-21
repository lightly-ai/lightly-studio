"""Export transport that calls the v1 REST API."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path
from uuid import UUID

import httpx

from lightly_studio.models.export_task import (
    ExportMcapAnnotationsBody,
    ExportSamplesBody,
    ExportTask,
)
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.transport.remote import http_requests

_ZIP_MEDIA_TYPE = "application/zip"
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
        """Raise `NotImplementedError`."""
        raise NotImplementedError("Exporting MCAP annotations over HTTP is not supported yet.")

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
