"""Tests of the HTTP ingestion transport for the writes of MCAP recordings and sequences."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio.models.collection import SampleType
from lightly_studio.models.dynamic_transform import DynamicTransformCreate, DynamicTransformTable
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.models.recording import RecordingFormat, RecordingView
from lightly_studio.models.sensor_calibration import SensorCalibrationCreate
from lightly_studio.models.sequence import SampleSequenceLinkCreate
from lightly_studio.models.static_transform import StaticTransformCreate
from lightly_studio.resolvers import (
    collection_resolver,
    mcap_group_component_definition_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sensor_calibration_resolver,
    sequence_resolver,
    static_transform_resolver,
)
from lightly_studio.transport.ingestion_transport import IngestionTransport
from lightly_studio.transport.remote import http_ingestion_transport, http_requests
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport
from tests.helpers_resolvers import create_collection, create_groups

CAMERA_MATRIX = [600.0, 0.0, 320.0, 0.0, 600.0, 240.0, 0.0, 0.0, 1.0]
TRANSFORM_FIELDS: dict[str, Any] = {
    "parent": "base_link",
    "child": "lidar",
    "qx": 0.0,
    "qy": 0.0,
    "qz": 0.0,
    "qw": 1.0,
    "tx": 1.0,
    "ty": 2.0,
    "tz": 3.0,
}


class TestHttpIngestionTransport:
    def test_add_sensor_calibrations(self, test_client: TestClient, db_session: Session) -> None:
        recording_id = _create_recording_id(session=db_session)
        front_id = _create_mcap_component_collection_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        calibration_ids = transport.add_sensor_calibrations(
            rows=[
                SensorCalibrationCreate(
                    recording_id=recording_id,
                    collection_id=front_id,
                    width=640,
                    height=480,
                    k=CAMERA_MATRIX,
                )
            ]
        )

        calibrations = sensor_calibration_resolver.get_all_by_recording_id(
            session=db_session, recording_id=recording_id
        )
        assert calibration_ids == [calibrations[0].sensor_calibration_id]
        assert calibrations[0].k == CAMERA_MATRIX

    def test_add_sensor_calibrations__empty(self, test_client: TestClient) -> None:
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(ValueError, match=r"^rows must be non-empty\.$"):
            transport.add_sensor_calibrations(rows=[])

    def test_add_static_transforms(self, test_client: TestClient, db_session: Session) -> None:
        recording_id = _create_recording_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transform_ids = transport.add_static_transforms(
            rows=[StaticTransformCreate(recording_id=recording_id, **TRANSFORM_FIELDS)]
        )

        rows = static_transform_resolver.get_all_by_recording_id(
            session=db_session, recording_id=recording_id
        )
        assert transform_ids == [rows[0].static_transform_id]
        assert (rows[0].parent, rows[0].child) == ("base_link", "lidar")

    def test_add_static_transforms__batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_ingestion_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        post = mocker.spy(http_requests, "post")
        recording_id = _create_recording_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transform_ids = transport.add_static_transforms(
            rows=[
                StaticTransformCreate(recording_id=recording_id, **TRANSFORM_FIELDS),
                StaticTransformCreate(
                    recording_id=recording_id, **{**TRANSFORM_FIELDS, "child": "camera"}
                ),
            ]
        )

        rows = static_transform_resolver.get_all_by_recording_id(
            session=db_session, recording_id=recording_id
        )
        child_by_id = {row.static_transform_id: row.child for row in rows}
        assert [child_by_id[transform_id] for transform_id in transform_ids] == ["lidar", "camera"]
        assert post.call_count == 2

    def test_add_dynamic_transforms(self, test_client: TestClient, db_session: Session) -> None:
        recording_id = _create_recording_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transform_ids = transport.add_dynamic_transforms(
            rows=[
                DynamicTransformCreate(
                    recording_id=recording_id, timestamp_ns=1_000, **TRANSFORM_FIELDS
                )
            ]
        )

        rows = db_session.exec(select(DynamicTransformTable)).all()
        assert transform_ids == [rows[0].dynamic_transform_id]
        assert (rows[0].recording_id, rows[0].timestamp_ns) == (recording_id, 1_000)

    def test_add_sensor_calibrations__batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_ingestion_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        post = mocker.spy(http_requests, "post")
        recording_ids = [_create_recording_id(session=db_session) for _ in range(2)]
        front_id = _create_mcap_component_collection_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        calibration_ids = transport.add_sensor_calibrations(
            rows=[
                SensorCalibrationCreate(
                    recording_id=recording_id,
                    collection_id=front_id,
                    width=640,
                    height=480,
                    k=CAMERA_MATRIX,
                )
                for recording_id in recording_ids
            ]
        )

        stored_ids = [
            sensor_calibration_resolver.get_all_by_recording_id(
                session=db_session, recording_id=recording_id
            )[0].sensor_calibration_id
            for recording_id in recording_ids
        ]
        assert calibration_ids == stored_ids
        assert post.call_count == 2

    def test_add_dynamic_transforms__batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_ingestion_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        post = mocker.spy(http_requests, "post")
        recording_id = _create_recording_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transform_ids = transport.add_dynamic_transforms(
            rows=[
                DynamicTransformCreate(
                    recording_id=recording_id, timestamp_ns=timestamp_ns, **TRANSFORM_FIELDS
                )
                for timestamp_ns in (1_000, 2_000)
            ]
        )

        rows = db_session.exec(select(DynamicTransformTable)).all()
        timestamp_by_id = {row.dynamic_transform_id: row.timestamp_ns for row in rows}
        assert [timestamp_by_id[transform_id] for transform_id in transform_ids] == [1_000, 2_000]
        assert post.call_count == 2

    def test_update_mcap_component_definition(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection_id = _create_mcap_component_collection_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transport.update_mcap_component_definition(
            collection_id=collection_id, channel_id=7, frame_id="cam_front"
        )

        definition = mcap_group_component_definition_resolver.get_by_collection_id(
            session=db_session, collection_id=collection_id
        )
        assert definition is not None
        assert (definition.channel_id, definition.frame_id) == (7, "cam_front")

    def test_update_mcap_component_definition__without_definition(
        self, test_client: TestClient
    ) -> None:
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(ValueError, match=r"^McapGroupComponentDefinition with collection_id"):
            transport.update_mcap_component_definition(
                collection_id=uuid4(), channel_id=7, frame_id=None
            )

    def test_create_recording(self, test_client: TestClient, db_session: Session) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        recording = transport.create_recording(
            dataset_id=collection.dataset_id,
            uri="/data/drive.mcap",
            recording_format=RecordingFormat.MCAP,
        )

        assert recording == RecordingView(
            recording_id=recording.recording_id,
            dataset_id=collection.dataset_id,
            format=RecordingFormat.MCAP,
            uri="/data/drive.mcap",
            reference_frame_ids=[],
        )
        stored = recording_resolver.get_by_id(
            session=db_session, recording_id=recording.recording_id
        )
        assert stored is not None
        assert stored.uri == "/data/drive.mcap"

    def test_create_recording__rejected_uri(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(ValueError, match=r"^The URI is not an MCAP file"):
            transport.create_recording(
                dataset_id=collection.dataset_id,
                uri="http://host/drive.mcap",
                recording_format=RecordingFormat.MCAP,
            )

    def test_create_mcap_sequence(self, test_client: TestClient, db_session: Session) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
        recording_id = recording_resolver.create(
            session=db_session,
            dataset_id=collection.dataset_id,
            uri="/data/drive.mcap",
            format_=RecordingFormat.MCAP,
        )
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        sample_id = transport.create_mcap_sequence(
            collection_id=collection.collection_id, recording_id=recording_id
        )

        sequence = mcap_group_sequence_resolver.get_by_id(session=db_session, sample_id=sample_id)
        assert sequence is not None
        assert sequence.recording_id == recording_id

    def test_create_mcap_sequence__unknown_recording(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
        recording_id = uuid4()
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(ValueError, match=f"Recording with id {recording_id} not found"):
            transport.create_mcap_sequence(
                collection_id=collection.collection_id, recording_id=recording_id
            )

    def test_set_reference_frame_ids(self, test_client: TestClient, db_session: Session) -> None:
        recording_id = _create_recording_id(session=db_session)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transport.set_reference_frame_ids(recording_id=recording_id, frame_ids=["map", "lidar"])

        recording = recording_resolver.get_by_id(session=db_session, recording_id=recording_id)
        assert recording is not None
        assert recording.reference_frame_ids == ["map", "lidar"]

    def test_set_reference_frame_ids__not_found(self, test_client: TestClient) -> None:
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(httpx.HTTPStatusError, match=r"404 Not Found"):
            transport.set_reference_frame_ids(recording_id=uuid4(), frame_ids=["map"])

    def test_add_sequence_samples(self, test_client: TestClient, db_session: Session) -> None:
        sequence_sample_id = _create_sequence_sample_id(session=db_session)
        _, group_ids = create_groups(session=db_session, count=1)
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transport.add_sequence_samples(
            sequence_sample_id=sequence_sample_id,
            links=[SampleSequenceLinkCreate(sample_id=group_ids[0], seq_number=0, timestamp_ns=5)],
        )

        links = sequence_resolver.get_sample_links(
            session=db_session, sequence_sample_id=sequence_sample_id
        )
        assert [(link.sample_id, link.seq_number, link.timestamp_ns) for link in links] == [
            (group_ids[0], 0, 5)
        ]

    def test_add_sequence_samples__unknown_sample(
        self, test_client: TestClient, db_session: Session
    ) -> None:
        sequence_sample_id = _create_sequence_sample_id(session=db_session)
        sample_id = uuid4()
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        with pytest.raises(ValueError, match=f"Sample with sample_id {sample_id} not found"):
            transport.add_sequence_samples(
                sequence_sample_id=sequence_sample_id,
                links=[SampleSequenceLinkCreate(sample_id=sample_id, seq_number=0)],
            )


def _create_recording_id(session: Session) -> UUID:
    collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
    return recording_resolver.create(
        session=session,
        dataset_id=collection.dataset_id,
        uri="/data/perception.mcap",
        format_=RecordingFormat.MCAP,
    )


def _create_mcap_component_collection_id(session: Session) -> UUID:
    group = create_collection(session=session, sample_type=SampleType.GROUP)
    components = collection_resolver.create_group_components(
        session=session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.MCAP)],
    )
    collection_id = components["front"].collection_id
    mcap_group_component_definition_resolver.create(
        session=session, collection_id=collection_id, mcap_data_type=McapDataType.VIDEO_FRAME
    )
    return collection_id


def _create_sequence_sample_id(session: Session) -> UUID:
    collection = create_collection(session=session, sample_type=SampleType.SEQUENCE)
    recording_id = recording_resolver.create(
        session=session,
        dataset_id=collection.dataset_id,
        uri="/data/perception.mcap",
        format_=RecordingFormat.MCAP,
    )
    return mcap_group_sequence_resolver.create(
        session=session, collection_id=collection.collection_id, recording_id=recording_id
    )
