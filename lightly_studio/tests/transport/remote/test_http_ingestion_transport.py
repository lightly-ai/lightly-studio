from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.core.mcap import matching
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.resolvers import mcap_group_component_definition_resolver
from lightly_studio.transport.ingestion_transport import IngestionTransport
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport
from tests.helpers_resolvers import create_collection


class TestHttpIngestionTransport:
    def test_add_images_from_path(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_images_from_path(
                    collection_id=uuid4(),
                    path="/images",
                    allowed_extensions=None,
                    embed=False,
                    tag_depth=0,
                    limit=None,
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

    def test_add_videos_from_path(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_videos_from_path(
                    collection_id=uuid4(),
                    path="/videos",
                    allowed_extensions=None,
                    num_decode_threads=None,
                    embed=False,
                    embed_frames=False,
                    target_fps=None,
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

    def test_add_mcaps_from_path(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_mcaps_from_path(
                    collection_id=uuid4(),
                    path="/recordings",
                    sync_component="lidar",
                    components=[],
                    sync_rule=matching.latest_at_or_before(max_diff_ns=1),
                    limit=None,
                    reference_frame_ids=None,
                    embed=False,
                )

    def test_add_sequence_samples(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(NotImplementedError):
                transport.add_sequence_samples(sequence_sample_id=uuid4(), links=[])
