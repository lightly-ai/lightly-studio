"""v1 routes for MCAP recordings and their calibrations, transforms, and sequences."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED, HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import datasets
from lightly_studio.core.mcap import add_mcaps, reference_frames
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.dataset import media_path
from lightly_studio.errors import NotFoundError
from lightly_studio.models.dynamic_transform import (
    DynamicTransformAddRequest,
    DynamicTransformAddResponse,
)
from lightly_studio.models.mcap_group_sequence import (
    McapSequenceCreateRequest,
    McapSequenceCreateResponse,
    McapSequenceRecordingView,
)
from lightly_studio.models.recording import (
    RecordingCreateRequest,
    RecordingView,
    ReferenceFramesSetRequest,
)
from lightly_studio.models.sensor_calibration import (
    SensorCalibrationAddRequest,
    SensorCalibrationAddResponse,
)
from lightly_studio.models.sequence import (
    SampleSequenceLinkAddRequest,
    SampleSequenceLinkView,
    SequenceTable,
)
from lightly_studio.models.static_transform import (
    StaticTransformAddRequest,
    StaticTransformAddResponse,
)
from lightly_studio.resolvers import (
    dynamic_transform_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sensor_calibration_resolver,
    sequence_resolver,
    static_transform_resolver,
)
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport

mcap_recordings_router = APIRouter()


@mcap_recordings_router.post(
    "/sensor_calibrations:add",
    status_code=HTTP_STATUS_CREATED,
    response_model=SensorCalibrationAddResponse,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_CREATE))],
)
def v1_add_sensor_calibrations(
    session: SessionDep, request: SensorCalibrationAddRequest
) -> SensorCalibrationAddResponse:
    """Add camera calibrations to MCAP recordings.

    No calibrations, an unknown recording, or a component that does not carry video frames
    gives status 400. A component that already has a calibration on the recording gives
    status 409.
    """
    calibration_ids = sensor_calibration_resolver.create_many(
        session=session, rows=request.sensor_calibrations
    )
    return SensorCalibrationAddResponse(sensor_calibration_ids=calibration_ids)


@mcap_recordings_router.post(
    "/static_transforms:add",
    status_code=HTTP_STATUS_CREATED,
    response_model=StaticTransformAddResponse,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_CREATE))],
)
def v1_add_static_transforms(
    session: SessionDep, request: StaticTransformAddRequest
) -> StaticTransformAddResponse:
    """Add static transforms between the coordinate frames of MCAP recordings.

    No transforms, an empty frame id, or an unknown recording gives status 400. An edge that
    the recording already has gives status 409.
    """
    transform_ids = static_transform_resolver.create_many(
        session=session, rows=request.static_transforms
    )
    return StaticTransformAddResponse(static_transform_ids=transform_ids)


@mcap_recordings_router.post(
    "/dynamic_transforms:add",
    status_code=HTTP_STATUS_CREATED,
    response_model=DynamicTransformAddResponse,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_CREATE))],
)
def v1_add_dynamic_transforms(
    session: SessionDep, request: DynamicTransformAddRequest
) -> DynamicTransformAddResponse:
    """Add dynamic transforms between the coordinate frames of MCAP recordings.

    No transforms, an empty frame id, or an unknown recording gives status 400.
    """
    transform_ids = dynamic_transform_resolver.create_many(
        session=session, rows=request.dynamic_transforms
    )
    return DynamicTransformAddResponse(dynamic_transform_ids=transform_ids)


@mcap_recordings_router.post(
    "/sequences/{sequence_sample_id}/samples:add",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_CREATE))],
)
def v1_add_sequence_samples(
    session: SessionDep, sequence_sample_id: UUID, request: SampleSequenceLinkAddRequest
) -> None:
    """Put samples in the slots of a sequence, in a single commit.

    An unknown sequence or sample, or a negative `seq_number`, gives status 400. A sample that
    is already in a sequence, or a slot that is taken, gives status 409. An empty list of links
    writes nothing and gives status 204, also for an unknown sequence.
    """
    sequence_resolver.add_samples(
        session=session, sequence_sample_id=sequence_sample_id, links=request.links
    )


@mcap_recordings_router.post(
    "/datasets/{dataset_id}/recordings",
    status_code=HTTP_STATUS_CREATED,
    response_model=RecordingView,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_CREATE))],
)
def v1_create_recording(
    session: SessionDep, dataset_id: UUID, request: RecordingCreateRequest
) -> RecordingView:
    """Add an MCAP recording to a dataset. The server does not read the file.

    An unknown dataset, or a URI that is not an MCAP file on the server or in a cloud bucket,
    gives status 400.
    """
    if not media_path.is_media_file(path=request.uri.strip(), extensions=add_mcaps.MCAP_EXTENSIONS):
        # The logs and the analytics get the errors. A URI can contain credentials.
        raise ValueError("The URI is not an MCAP file on the server or in a cloud bucket.")
    return LocalIngestionTransport(session=session).create_recording(
        dataset_id=dataset_id, uri=request.uri, recording_format=request.format
    )


@mcap_recordings_router.post(
    "/collections/{collection_id}/mcap_sequences",
    status_code=HTTP_STATUS_CREATED,
    response_model=McapSequenceCreateResponse,
    dependencies=[Depends(authorization.require(action=Action.SAMPLE_CREATE))],
)
def v1_create_mcap_sequence(
    session: SessionDep, collection_id: UUID, request: McapSequenceCreateRequest
) -> McapSequenceCreateResponse:
    """Add an MCAP sequence for a recording to a sequence collection.

    A collection that does not exist or is not a sequence collection, or a recording that does
    not exist or is in a different dataset, gives status 400.
    """
    sample_id = mcap_group_sequence_resolver.create(
        session=session, collection_id=collection_id, recording_id=request.recording_id
    )
    return McapSequenceCreateResponse(sample_id=sample_id)


@mcap_recordings_router.get(
    "/datasets/{dataset_id}/mcap_sequences", response_model=list[McapSequenceRecordingView]
)
def v1_read_mcap_sequences(
    session: SessionDep, dataset_id: UUID
) -> list[McapSequenceRecordingView]:
    """Get the MCAP sequences of a dataset with their recordings, ordered by creation time.

    An unknown dataset gives status 404.
    """
    datasets.validate_dataset_exists(session=session, dataset_id=dataset_id)
    sequences = mcap_group_sequence_resolver.get_all_by_dataset_id(
        session=session, dataset_id=dataset_id
    )
    return [McapSequenceRecordingView.model_validate(sequence) for sequence in sequences]


@mcap_recordings_router.get(
    "/sequences/{sequence_sample_id}/samples", response_model=list[SampleSequenceLinkView]
)
def v1_read_sequence_samples(
    session: SessionDep, sequence_sample_id: UUID
) -> list[SampleSequenceLinkView]:
    """Get the samples in the slots of a sequence, ordered by `seq_number`.

    An unknown sequence gives status 404.
    """
    if session.get(SequenceTable, sequence_sample_id) is None:
        raise NotFoundError(f"Sequence with ID {sequence_sample_id} not found.")
    links = sequence_resolver.get_sample_links(
        session=session, sequence_sample_id=sequence_sample_id
    )
    return [SampleSequenceLinkView.model_validate(link) for link in links]


@mcap_recordings_router.get("/recordings/{recording_id}", response_model=RecordingView)
def v1_read_recording(session: SessionDep, recording_id: UUID) -> RecordingView:
    """Get an MCAP recording.

    An unknown recording gives status 404.
    """
    recording = recording_resolver.get_by_id(session=session, recording_id=recording_id)
    if recording is None:
        raise NotFoundError(f"Recording with ID {recording_id} not found.")
    return RecordingView.model_validate(obj=recording)


@mcap_recordings_router.post(
    "/recordings/{recording_id}:setReferenceFrames",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.COLLECTION_UPDATE))],
)
def v1_set_reference_frames(
    session: SessionDep, recording_id: UUID, request: ReferenceFramesSetRequest
) -> None:
    """Set the frames the scene of an MCAP recording can be shown in, in menu order.

    An unknown recording gives status 404. An empty or repeated frame id gives status 400.
    """
    if recording_resolver.get_by_id(session=session, recording_id=recording_id) is None:
        raise NotFoundError(f"Recording with ID {recording_id} not found.")
    reference_frames.check_reference_frame_ids(frame_ids=request.reference_frame_ids)
    recording_resolver.set_reference_frame_ids(
        session=session, recording_id=recording_id, frame_ids=request.reference_frame_ids
    )
