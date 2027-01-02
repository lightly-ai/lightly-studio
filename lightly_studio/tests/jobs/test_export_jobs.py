from __future__ import annotations

import contextlib
import tempfile
from pathlib import Path

import pytest
from pydantic import JsonValue
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.export import mcap_dataset_annotation_export, mcap_scene_update_export
from lightly_studio.jobs import export_jobs
from lightly_studio.models.export_task import ExportMcapAnnotationsResult
from lightly_studio.resolvers import export_job_resolver
from tests.helpers_resolvers import create_collection

FILE_NAME = "recording_labeled.mcap"


@pytest.fixture
def job_session(db_session: Session, mocker: MockerFixture, tmp_path: Path) -> Session:
    mocker.patch.object(tempfile, "mkdtemp", return_value=str(tmp_path))
    mocker.patch.object(db_manager, "session", return_value=contextlib.nullcontext(db_session))
    mocker.patch.object(
        mcap_dataset_annotation_export, "write_dataset_annotation_files", side_effect=_write_file
    )
    return db_session


def test_export_mcap_annotations(job_session: Session) -> None:
    job_input = _job_input(session=job_session, output_dir=None)

    result = ExportMcapAnnotationsResult.model_validate(
        export_jobs.export_mcap_annotations(job_input=job_input, _report_progress=_no_progress)
    )

    assert result.uris == [FILE_NAME]
    assert result.export_key is not None
    export_job = export_job_resolver.get(session=job_session, export_key=result.export_key)
    assert export_job is not None
    assert [path.name for path in Path(export_job.export_path).iterdir()] == [FILE_NAME]


def test_export_mcap_annotations__cloud(job_session: Session, mocker: MockerFixture) -> None:
    uri = f"s3://bucket/labels/{FILE_NAME}"
    upload = mocker.patch.object(mcap_scene_update_export, "upload", return_value=[uri])
    job_input = _job_input(session=job_session, output_dir="s3://bucket/labels")

    result = export_jobs.export_mcap_annotations(job_input=job_input, _report_progress=_no_progress)

    assert result == {"uris": [uri], "export_key": None}
    assert upload.call_args.kwargs["output_dir"] == "s3://bucket/labels"
    assert [path.name for path in upload.call_args.kwargs["local_paths"]] == [FILE_NAME]


@pytest.mark.parametrize("output_dir", ["/srv", "memory://out", "http://host/out", "local://out"])
def test_export_mcap_annotations__not_in_cloud(job_session: Session, output_dir: str) -> None:
    job_input = _job_input(session=job_session, output_dir=output_dir)

    with pytest.raises(ValueError, match=r"^The output folder is not in a cloud bucket\.$"):
        export_jobs.export_mcap_annotations(job_input=job_input, _report_progress=_no_progress)


def test_export_mcap_annotations__failure_removes_folder(
    job_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    mocker.patch.object(export_job_resolver, "create", side_effect=ValueError("failed"))
    job_input = _job_input(session=job_session, output_dir=None)

    with pytest.raises(ValueError, match="failed"):
        export_jobs.export_mcap_annotations(job_input=job_input, _report_progress=_no_progress)

    assert not tmp_path.exists()


def _job_input(session: Session, output_dir: str | None) -> dict[str, JsonValue]:
    return {
        "collection_id": str(create_collection(session=session).collection_id),
        "sequence_ids": [],
        "annotation_source": "ground_truth",
        "target_frame_id": None,
        "topic": "/labels",
        "suffix": "_labeled",
        "output_dir": output_dir,
    }


def _write_file(local_dir: Path, **_kwargs: object) -> list[Path]:
    (local_dir / FILE_NAME).write_bytes(b"mcap")
    return [local_dir / FILE_NAME]


def _no_progress(current: int, total: int) -> None:
    pass
