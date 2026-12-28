"""Background jobs that export annotations. The input is the v1 route body and `collection_id`."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from uuid import UUID

from pydantic import JsonValue

from lightly_studio.database import db_manager
from lightly_studio.dataset import media_path
from lightly_studio.export import mcap_dataset_annotation_export, mcap_scene_update_export
from lightly_studio.jobs import job_function
from lightly_studio.jobs.job_function import JobInput, ProgressCallback
from lightly_studio.models.export_task import ExportMcapAnnotationsBody, ExportMcapAnnotationsResult
from lightly_studio.resolvers import export_job_resolver

EXPORT_MCAP_ANNOTATIONS = "export_mcap_annotations"


def export_mcap_annotations(job_input: JobInput, _report_progress: ProgressCallback) -> JsonValue:
    """Export cuboids as annotation MCAPs. Return the JSON of `ExportMcapAnnotationsResult`.

    The server uploads the files to `output_dir` with its credentials. Without `output_dir`,
    the server keeps the files for one download with the export key.

    Raises:
        ValueError: If `output_dir` is not in a cloud bucket, or the annotation source is unknown.
        ExportError: If the files cannot be written or uploaded.
    """
    body = job_function.parse_body(body_class=ExportMcapAnnotationsBody, job_input=job_input)
    collection_id = job_function.get_collection_id(job_input=job_input)
    if body.output_dir is None:
        return _export_for_download(collection_id=collection_id, body=body).model_dump(mode="json")
    check_output_dir(output_dir=body.output_dir)
    with tempfile.TemporaryDirectory() as local_dir:
        local_paths = _write_files(collection_id=collection_id, body=body, folder=Path(local_dir))
        uris = mcap_scene_update_export.upload(local_paths=local_paths, output_dir=body.output_dir)
    return ExportMcapAnnotationsResult(uris=uris).model_dump(mode="json")


def check_output_dir(output_dir: str) -> None:
    """Check that `output_dir` is in a cloud bucket. An editor must not write to the server.

    Raises:
        ValueError: If `output_dir` is not in a cloud bucket.
    """
    if not media_path.is_in_cloud(path=output_dir):
        # The logs and the job status get the error. A path can contain credentials.
        raise ValueError("The output folder is not in a cloud bucket.")


def _export_for_download(
    collection_id: UUID, body: ExportMcapAnnotationsBody
) -> ExportMcapAnnotationsResult:
    # The download route deletes the parent folder of the export.
    export_dir = Path(tempfile.mkdtemp())
    export_folder = export_dir / "mcap_annotations"
    try:
        export_folder.mkdir()
        paths = _write_files(collection_id=collection_id, body=body, folder=export_folder)
        with db_manager.session() as session:
            export_key = export_job_resolver.create(
                session=session, collection_id=collection_id, export_path=str(export_folder)
            ).export_key
    except Exception:
        shutil.rmtree(export_dir, ignore_errors=True)
        raise
    return ExportMcapAnnotationsResult(uris=[path.name for path in paths], export_key=export_key)


def _write_files(collection_id: UUID, body: ExportMcapAnnotationsBody, folder: Path) -> list[Path]:
    with db_manager.session() as session:
        return mcap_dataset_annotation_export.write_dataset_annotation_files(
            session=session, group_collection_id=collection_id, body=body, local_dir=folder
        )
