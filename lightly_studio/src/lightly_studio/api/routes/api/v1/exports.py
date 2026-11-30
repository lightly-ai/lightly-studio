"""v1 routes to export the samples of a collection and to download the export."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from lightly_studio.api.routes.api import export
from lightly_studio.api.routes.api.export import ExportKeyResponse
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.export_task import ExportSamplesBody, ExportTask
from lightly_studio.resolvers import export_job_resolver
from lightly_studio.services import image_export_service

exports_router = APIRouter()


@exports_router.post("/collections/{collection_id}/exports")
def v1_create_export(
    session: SessionDep, collection_id: UUID, body: ExportSamplesBody
) -> ExportKeyResponse:
    """Export the image samples of a collection on the server. Download it with the key."""
    export_name = image_export_service.export_name(export_format=body.export_format)
    export_dir = Path(tempfile.mkdtemp())
    export_path = export_dir / export_name
    try:
        image_export_service.export_images(
            session=session,
            collection_id=collection_id,
            request=body.request,
            limit=body.limit,
            task=ExportTask(
                export_format=body.export_format,
                output_path=export_path,
                annotation_collection_id=body.annotation_collection_id,
            ),
        )
        export_job = export_job_resolver.create(
            session=session, collection_id=collection_id, export_path=str(export_path)
        )
    except Exception:
        shutil.rmtree(export_dir, ignore_errors=True)
        raise
    return ExportKeyResponse(export_key=export_job.export_key)


@exports_router.get("/collections/{collection_id}/exports/{export_key}")
def v1_download_export(
    session: SessionDep, collection_id: UUID, export_key: UUID
) -> StreamingResponse:
    """Download an export once. A folder downloads as a zip file with the folder at its root."""
    return export.stream_export(session=session, collection_id=collection_id, export_key=export_key)
