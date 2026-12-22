"""v1 routes to export the samples or MCAP annotations of a collection, and to download them."""

from __future__ import annotations

import logging
import mimetypes
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from lightly_studio.api.dependencies import authorization, jobs
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.api.routes.api.export import ExportKeyResponse
from lightly_studio.api.routes.api.status import HTTP_STATUS_ACCEPTED
from lightly_studio.database import db_manager
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.export import mcap_dataset_annotation_export
from lightly_studio.jobs import export_jobs
from lightly_studio.models.export_task import (
    ExportMcapAnnotationsBody,
    ExportSamplesBody,
    ExportTask,
)
from lightly_studio.models.job import JobStartedView
from lightly_studio.resolvers import export_job_resolver
from lightly_studio.services import export_service

_STREAM_CHUNK_SIZE_BYTES = 64 * 1024
logger = logging.getLogger(__name__)

exports_router = APIRouter()


@exports_router.post(
    "/collections/{collection_id}/exports",
    dependencies=[Depends(authorization.require(action=Action.EXPORT_CREATE))],
)
def v1_create_export(
    session: SessionDep, collection_id: UUID, body: ExportSamplesBody
) -> ExportKeyResponse:
    """Export the samples of a collection on the server. Download it with the key."""
    export_name = export_service.export_name(export_format=body.export_format)
    export_dir = Path(tempfile.mkdtemp())
    export_path = export_dir / export_name
    try:
        export_service.export_samples(
            session=session,
            collection_id=collection_id,
            request=body.request,
            limit=body.limit,
            task=ExportTask(
                export_format=body.export_format,
                output_path=export_path,
                annotation_collection_id=body.annotation_collection_id,
                image_extension=body.image_extension,
            ),
        )
        export_job = export_job_resolver.create(
            session=session, collection_id=collection_id, export_path=str(export_path)
        )
    except Exception:
        shutil.rmtree(export_dir, ignore_errors=True)
        raise
    return ExportKeyResponse(export_key=export_job.export_key)


@exports_router.post(
    "/collections/{collection_id}/annotations:exportMcap",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=export_jobs.EXPORT_MCAP_ANNOTATIONS))],
)
def v1_export_mcap_annotations(
    session: SessionDep, collection_id: UUID, body: ExportMcapAnnotationsBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that exports cuboids of an MCAP dataset as SceneUpdate annotation MCAPs.

    The collection is the GROUP collection of the dataset. The job result is the JSON of
    `ExportMcapAnnotationsResult`, with an export key if `output_dir` is None. An `output_dir`
    must be in a cloud bucket. An unknown annotation source gives status 400.
    """
    # Raises before the job starts, so that the client gets the same error as in local mode.
    mcap_dataset_annotation_export.get_annotation_collection(
        session=session, group_collection_id=collection_id, annotation_source=body.annotation_source
    )
    if body.output_dir is not None:
        export_jobs.check_output_dir(output_dir=body.output_dir)
    return jobs.start_job(
        runner=runner,
        job_name=export_jobs.EXPORT_MCAP_ANNOTATIONS,
        collection_id=collection_id,
        body=body,
    )


@exports_router.get("/collections/{collection_id}/exports/{export_key}")
def v1_download_export(collection_id: UUID, export_key: UUID) -> StreamingResponse:
    """Download an export one time. A folder downloads as a zip file with the folder at its root."""
    # No SessionDep: FastAPI keeps a dependency open until the download ends.
    with db_manager.session() as session:
        export_path = _get_export_path(
            session=session, collection_id=collection_id, export_key=export_key
        )
    if not export_path.exists():
        raise NotFoundError("Export file not found.")
    if export_path.is_dir():
        export_path = _zip_export_folder(folder=export_path, export_key=export_key)
        media_type: str | None = "application/zip"
    else:
        media_type, _ = mimetypes.guess_type(export_path.name)
    return StreamingResponse(
        content=_stream_and_delete(export_path=export_path, export_key=export_key),
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={export_path.name}"},
    )


def _get_export_path(session: Session, collection_id: UUID, export_key: UUID) -> Path:
    """Get the path of an export. Read it before the session closes, because the close expires it.

    Raises:
        NotFoundError: If the export does not exist or belongs to another collection.
    """
    export_job = export_job_resolver.get(session=session, export_key=export_key)
    if export_job is None or export_job.collection_id != collection_id:
        raise NotFoundError("Export key not found.")
    return Path(export_job.export_path)


def _stream_and_delete(export_path: Path, export_key: UUID) -> Iterator[bytes]:
    """Stream the export file, then delete the export."""
    try:
        with export_path.open("rb") as file:
            while chunk := file.read(_STREAM_CHUNK_SIZE_BYTES):
                yield chunk
    finally:
        _delete_export(export_dir=export_path.parent, export_key=export_key)


def _zip_export_folder(folder: Path, export_key: UUID) -> Path:
    """Write a zip file of the folder next to it. Delete the export if this fails."""
    try:
        archive = shutil.make_archive(
            base_name=str(folder), format="zip", root_dir=folder.parent, base_dir=folder.name
        )
    except Exception:
        _delete_export(export_dir=folder.parent, export_key=export_key)
        raise
    return Path(archive)


def _delete_export(export_dir: Path, export_key: UUID) -> None:
    """Delete the temporary folder and the job of an export. Log a failure of the job delete."""
    shutil.rmtree(export_dir, ignore_errors=True)
    try:
        with db_manager.session() as session:
            export_job_resolver.delete(session=session, export_key=export_key)
    except SQLAlchemyError:
        logger.exception("Failed to delete export job %s.", export_key)
