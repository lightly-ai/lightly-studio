from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.core.mcap import matching
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import (
    McapDataType,
    McapGroupComponentDefinitionCreate,
)
from lightly_studio.resolvers import collection_resolver, mcap_group_component_definition_resolver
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

    def test_add_mcap_component_definitions(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        group = create_collection(
            session=db_session, collection_name="group", sample_type=SampleType.GROUP
        )
        components = collection_resolver.create_group_components(
            session=db_session,
            parent_collection_id=group.collection_id,
            components=[("front", SampleType.MCAP), ("lidar", SampleType.MCAP)],
        )
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transport.add_mcap_component_definitions(
            rows=[
                McapGroupComponentDefinitionCreate(
                    collection_id=components["front"].collection_id,
                    mcap_data_type=McapDataType.VIDEO_FRAME,
                    frame_id="main",
                    channel_id=3,
                ),
                McapGroupComponentDefinitionCreate(
                    collection_id=components["lidar"].collection_id,
                    mcap_data_type=McapDataType.POINT_CLOUD,
                ),
            ]
        )

        assert mcap_group_component_definition_resolver.get_named_data_types_by_group_collection_id(
            session=db_session, group_collection_id=group.collection_id
        ) == [("front", McapDataType.VIDEO_FRAME), ("lidar", McapDataType.POINT_CLOUD)]
        front = mcap_group_component_definition_resolver.get_by_collection_id(
            session=db_session, collection_id=components["front"].collection_id
        )
        assert front is not None
        assert (front.frame_id, front.channel_id) == ("main", 3)

    def test_add_mcap_component_definitions__not_component(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        root = create_collection(session=db_session, collection_name="root")
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(ValueError, match="Group component definition with collection_id"):
            transport.add_mcap_component_definitions(
                rows=[
                    McapGroupComponentDefinitionCreate(
                        collection_id=root.collection_id, mcap_data_type=McapDataType.VIDEO_FRAME
                    )
                ]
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
