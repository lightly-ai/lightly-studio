from __future__ import annotations

import contextlib
import re
import time
from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.core.mcap import matching
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.database import db_manager
from lightly_studio.jobs import job_runner
from lightly_studio.jobs.in_process_job_runner import InProcessJobRunner
from lightly_studio.models.collection import SampleType
from lightly_studio.models.ingestion_job import AddMcapsFromPathBody
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import (
    image_resolver,
    mcap_group_component_definition_resolver,
    video_resolver,
)
from lightly_studio.transport.ingestion_transport import IngestionTransport
from lightly_studio.transport.remote import http_job
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport
from tests.core.mcap import helpers as mcap_helpers
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import create_video_file

MCAP_COMPONENTS = [
    McapComponentSpec(
        name="pcl_front",
        mcap_data_type=McapDataType.POINT_CLOUD,
        topic=mcap_helpers.LIDAR_POINTS_TOPIC,
        frame_id=mcap_helpers.LIDAR_FRAME_ID,
    ),
]


@pytest.fixture
def transport(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> Generator[HttpIngestionTransport, None, None]:
    """The transport for the app in this process. The jobs run in a new runner."""
    runner = InProcessJobRunner()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    # DuckDB has one connection, so the jobs use the test session.
    mocker.patch.object(db_manager, "session", return_value=contextlib.nullcontext(db_session))
    mocker.patch.object(time, "sleep")
    yield HttpIngestionTransport(client=test_client)
    runner.shutdown()
    app.dependency_overrides.pop(job_runner.get_job_runner, None)


class TestHttpIngestionTransport:
    def test_add_images_from_path(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        Image.new("RGB", (10, 10)).save(tmp_path / "image1.jpg")
        Image.new("RGB", (10, 10)).save(tmp_path / "image2.png")

        transport.add_images_from_path(
            collection_id=collection_id,
            path=str(tmp_path),
            allowed_extensions=[".JPG"],
            embed=False,
            tag_depth=0,
            limit=None,
        )

        images = image_resolver.get_all_by_collection_id(
            session=db_session, collection_id=collection_id
        ).samples
        assert [image.file_name for image in images] == ["image1.jpg"]

    def test_add_images_from_path__missing_path(
        self, transport: HttpIngestionTransport, tmp_path: Path
    ) -> None:
        path = tmp_path / "missing"

        with pytest.raises(ValueError, match=rf"Path does not exist: {re.escape(str(path))}$"):
            transport.add_images_from_path(
                collection_id=uuid4(),
                path=str(path),
                allowed_extensions=None,
                embed=False,
                tag_depth=0,
                limit=None,
            )

    def test_add_images_from_path__invalid_limit(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id

        with pytest.raises(ValueError, match=r"limit must be greater than 0, got 0\."):
            transport.add_images_from_path(
                collection_id=collection_id,
                path=str(tmp_path),
                allowed_extensions=None,
                embed=False,
                tag_depth=0,
                limit=0,
            )

    def test_add_images(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_images(collection_id=uuid4(), images=[])

    def test_add_directory_tags(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_directory_tags(
                    collection_id=uuid4(), path="/images", sample_ids=[], tag_depth=1
                )

    def test_embed_images(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.embed_images(collection_id=uuid4(), sample_ids=[])

    def test_add_videos_from_path(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id
        create_video_file(output_path=tmp_path / "video1.mp4", width=16, height=16, num_frames=2)
        create_video_file(output_path=tmp_path / "video2.mov", width=16, height=16, num_frames=2)

        transport.add_videos_from_path(
            collection_id=collection_id,
            path=str(tmp_path),
            allowed_extensions=[".mp4"],
            num_decode_threads=1,
            embed=False,
            embed_frames=False,
            target_fps=None,
            limit=None,
            use_hardware_decoder=False,
        )

        videos = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=collection_id
        ).samples
        assert [video.file_name for video in videos] == ["video1.mp4"]

    def test_add_videos_from_path__missing_path(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id

        with pytest.raises(ValueError, match=r"Path does not exist: .*missing$"):
            transport.add_videos_from_path(
                collection_id=collection_id,
                path=str(tmp_path / "missing"),
                allowed_extensions=None,
                num_decode_threads=None,
                embed=False,
                embed_frames=False,
                target_fps=None,
                limit=None,
            )

    def test_add_videos_from_path__invalid_target_fps(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id

        with pytest.raises(ValueError, match=r"target_fps must be greater than 0, got 0\.0\."):
            transport.add_videos_from_path(
                collection_id=collection_id,
                path=str(tmp_path),
                allowed_extensions=None,
                num_decode_threads=None,
                embed=False,
                embed_frames=False,
                target_fps=0,
                limit=None,
            )

    def test_add_videos(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_videos(
                    collection_id=uuid4(), paths=[], embed_frames=False, target_fps=None
                )

    def test_embed_videos(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.embed_videos(collection_id=uuid4(), sample_ids=[])

    def test_add_group_samples(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_group_samples(collection_id=uuid4(), groups=[])

    @pytest.mark.parametrize(
        "method", ["add_sensor_calibrations", "add_static_transforms", "add_dynamic_transforms"]
    )
    def test_add_recording_rows(self, method: str) -> None:
        with httpx.Client() as client:
            transport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                getattr(transport, method)(rows=[])

    def test_create_mcap_components(self, test_client: TestClient, db_session: Session) -> None:
        group = create_collection(
            session=db_session, collection_name="group", sample_type=SampleType.GROUP
        )
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transport.create_mcap_components(
            group_collection_id=group.collection_id,
            components=[("front", McapDataType.VIDEO_FRAME), ("lidar", McapDataType.POINT_CLOUD)],
        )

        created = mcap_group_component_definition_resolver.get_components_by_group_collection_id(
            session=db_session, group_collection_id=group.collection_id
        )
        assert [(c.name, c.mcap_data_type) for c in created] == [
            ("front", McapDataType.VIDEO_FRAME),
            ("lidar", McapDataType.POINT_CLOUD),
        ]

    def test_create_mcap_components__not_group(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        root = create_collection(session=db_session, collection_name="root")
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(
            ValueError, match=r"^Can only create group components for collections of type GROUP\.$"
        ):
            transport.create_mcap_components(
                group_collection_id=root.collection_id,
                components=[("front", McapDataType.VIDEO_FRAME)],
            )

    def test_update_mcap_component_definition(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.update_mcap_component_definition(
                    collection_id=uuid4(), channel_id=7, frame_id="cam_front"
                )

    def test_add_mcaps_from_path(self, mocker: MockerFixture) -> None:
        # The parity tests of `McapDataset.add_mcaps_from_path` run the job end to end.
        run_job = mocker.patch.object(http_job, "run_job")
        client = mocker.MagicMock()
        collection_id = uuid4()

        HttpIngestionTransport(client=client).add_mcaps_from_path(
            collection_id=collection_id,
            path="/recordings",
            sync_component="pcl_front",
            components=MCAP_COMPONENTS,
            sync_rule=matching.closest(max_diff_ns=10),
            limit=2,
            reference_frame_ids=["map"],
            embed=False,
        )

        run_job.assert_called_once_with(
            client=client,
            path=f"/collections/{collection_id}/samples:addMcapsFromPath",
            body=AddMcapsFromPathBody(
                path="/recordings",
                sync_component="pcl_front",
                components=MCAP_COMPONENTS,
                sync_rule=matching.BuiltInMatch(kind="closest", max_diff_ns=10),
                limit=2,
                reference_frame_ids=["map"],
                embed=False,
            ),
        )

    def test_add_mcaps_from_path__custom_sync_rule(self, mocker: MockerFixture) -> None:
        run_job = mocker.patch.object(http_job, "run_job")
        transport = HttpIngestionTransport(client=mocker.MagicMock())

        with pytest.raises(ValueError, match=r"^A custom sync rule cannot run on the server\."):
            transport.add_mcaps_from_path(
                collection_id=uuid4(),
                path="/recordings",
                sync_component="pcl_front",
                components=MCAP_COMPONENTS,
                sync_rule=lambda query_ns, candidates_ns: None,  # noqa: ARG005
                limit=None,
                reference_frame_ids=None,
                embed=False,
            )
        run_job.assert_not_called()

    def test_add_sequence_samples(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_sequence_samples(sequence_sample_id=uuid4(), links=[])
