"""Ingestion transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

import httpx
from pydantic import TypeAdapter

from lightly_studio.core import path_utils
from lightly_studio.core.create_sample import CreateSample
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.matching import BuiltInMatch, MatchFunction
from lightly_studio.models.dynamic_transform import (
    DynamicTransformAddRequest,
    DynamicTransformAddResponse,
    DynamicTransformCreate,
)
from lightly_studio.models.group_requests import GroupSamplesAddRequest, GroupSamplesAddResponse
from lightly_studio.models.image import AddImagesResult, ImageCreate
from lightly_studio.models.ingestion_job import (
    AddImagesBody,
    AddImagesFromPathBody,
    AddMcapsFromPathBody,
    AddVideosBody,
    AddVideosFromPathBody,
    EmbedAnnotationsBody,
    EmbedSamplesBody,
)
from lightly_studio.models.mcap_group_component_definition import (
    McapComponentsCreateRequest,
    McapDataType,
    McapDefinitionUpdateRequest,
)
from lightly_studio.models.mcap_group_sequence import (
    McapSequenceCreateRequest,
    McapSequenceCreateResponse,
)
from lightly_studio.models.recording import (
    RecordingCreateRequest,
    RecordingFormat,
    RecordingView,
    ReferenceFramesSetRequest,
)
from lightly_studio.models.sensor_calibration import (
    SensorCalibrationAddRequest,
    SensorCalibrationAddResponse,
    SensorCalibrationCreate,
)
from lightly_studio.models.sequence import SampleSequenceLinkAddRequest, SampleSequenceLinkCreate
from lightly_studio.models.static_transform import (
    StaticTransformAddRequest,
    StaticTransformAddResponse,
    StaticTransformCreate,
)
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST, DirectoryTagsAddRequest
from lightly_studio.transport.remote import component_samples, http_job, http_requests
from lightly_studio.utils import batching

# A large write can take longer than the read timeout of the client.
_WRITE_TIMEOUT = httpx.Timeout(timeout=5.0, read=None)
_VIDEO_PATH_TO_ID_ADAPTER = TypeAdapter(dict[str, UUID])


class HttpIngestionTransport:
    """Implements `IngestionTransport` over HTTP.

    The files are not uploaded, so the paths must be on the server or in a cloud bucket. The slow
    writes run through a job on the server, so that they do not hit the request timeout.
    """

    def __init__(self, client: httpx.Client) -> None:
        """Create the transport with an HTTP client for the Studio backend."""
        self._client = client

    def add_images_from_path(  # noqa: PLR0913
        self,
        collection_id: UUID,
        path: str,
        allowed_extensions: Sequence[str] | None,
        embed: bool,
        tag_depth: int,
        limit: int | None,
    ) -> None:
        """Add the raw images from a path that the server can read to a collection.

        Raises:
            ValueError: If the options are not valid or the path does not exist on the server.
            JobFailedError: If the job fails for a different reason.
        """
        http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:addImagesFromPath",
            body=AddImagesFromPathBody(
                path=path,
                allowed_extensions=allowed_extensions,
                embed=embed,
                tag_depth=tag_depth,
                limit=limit,
            ),
        )

    def add_images(self, collection_id: UUID, images: Sequence[ImageCreate]) -> AddImagesResult:
        """Add images with known dimensions to a collection.

        Raises:
            ValueError: If the input is not valid.
            JobFailedError: If the job fails for a different reason.
        """
        result = http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:addImages",
            body=AddImagesBody(images=images),
        )
        return AddImagesResult.model_validate(result)

    def add_directory_tags(
        self, collection_id: UUID, path: str, sample_ids: Sequence[UUID], tag_depth: int
    ) -> None:
        """Tag images with the names of the folders between `path` and the image file.

        Sends one request for each batch of samples. If a batch fails, the earlier batches stay
        tagged.

        Raises:
            ValueError: If `tag_depth` is negative, a sample is not in the collection, or an image
                is not below `path`.
        """
        if tag_depth < 0:
            raise ValueError(f"tag_depth must be non-negative, got {tag_depth}.")
        if tag_depth == 0:
            return
        # The server can have another working directory than the client.
        absolute_path = path_utils.normalize_path_root(path=path)
        for batch in batching.batched(items=sample_ids, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            request = DirectoryTagsAddRequest(
                path=absolute_path, sample_ids=batch, tag_depth=tag_depth
            )
            http_requests.post(
                client=self._client,
                path=f"/collections/{collection_id}/tags:addFromDirectories",
                body=request.model_dump(mode="json"),
            )

    def embed_images(self, collection_id: UUID, sample_ids: Sequence[UUID]) -> None:
        """Compute embeddings for images with the default embedding model of the collection.

        The images of the collection without an embedding of the default model get one too.

        Raises:
            ValueError: If a sample is not in the collection.
            JobFailedError: If the job fails.
        """
        http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:embedImages",
            body=EmbedSamplesBody(sample_ids=sample_ids),
        )

    def add_videos_from_path(  # noqa: PLR0913
        self,
        collection_id: UUID,
        path: str,
        allowed_extensions: Sequence[str] | None,
        num_decode_threads: int | None,
        embed: bool,
        embed_frames: bool,
        target_fps: float | None,
        limit: int | None,
        use_hardware_decoder: bool = True,
    ) -> None:
        """Add the raw videos from a path that the server can read to a collection.

        Raises:
            ValueError: If the options are not valid or the path does not exist on the server.
            JobFailedError: If the job fails for a different reason.
        """
        http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:addVideosFromPath",
            body=AddVideosFromPathBody(
                path=path,
                allowed_extensions=allowed_extensions,
                num_decode_threads=num_decode_threads,
                embed=embed,
                embed_frames=embed_frames,
                target_fps=target_fps,
                limit=limit,
                use_hardware_decoder=use_hardware_decoder,
            ),
        )

    def add_videos(
        self,
        collection_id: UUID,
        paths: Sequence[str],
        embed_frames: bool,
        target_fps: float | None,
    ) -> dict[str, UUID]:
        """Add videos from a list of file paths to a collection.

        Raises:
            ValueError: If `target_fps` is not valid.
            JobFailedError: If the job fails for a different reason.
        """
        result = http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:addVideos",
            body=AddVideosBody(paths=paths, embed_frames=embed_frames, target_fps=target_fps),
        )
        return _VIDEO_PATH_TO_ID_ADAPTER.validate_python(result)

    def embed_videos(self, collection_id: UUID, sample_ids: Sequence[UUID]) -> None:
        """Compute embeddings for videos with the default video embedding model.

        The videos of the collection without an embedding of the default model get one too.

        Raises:
            ValueError: If a sample is not in the collection.
            JobFailedError: If the job fails.
        """
        http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:embedVideos",
            body=EmbedSamplesBody(sample_ids=sample_ids),
        )

    def embed_annotations(self, collection_id: UUID) -> None:
        """Compute embeddings for the annotations of an annotation source that have no embedding.

        Raises:
            ValueError: If the collection is not an annotation source.
            JobFailedError: If the job fails.
        """
        http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:embedAnnotations",
            body=EmbedAnnotationsBody(),
        )

    def add_group_samples(
        self, collection_id: UUID, groups: Sequence[Mapping[str, CreateSample]]
    ) -> list[UUID]:
        """Add group samples and their component samples to a group collection.

        Raises:
            ValueError: If a sample is not a `CreateImage`, `CreateVideo` or `CreateMcap`, if a
                component name is unknown, if a sample type is not the sample type of its
                component, or if all image and video files are missing or broken.
        """
        request = GroupSamplesAddRequest(
            groups=[
                {
                    name: component_samples.to_component_sample(create_sample=sample)
                    for name, sample in group.items()
                }
                for group in groups
            ]
        )
        response = http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}/group_samples:add",
            body=request.model_dump(mode="json"),
            timeout=_WRITE_TIMEOUT,
        )
        return GroupSamplesAddResponse.model_validate(obj=response).group_sample_ids

    def add_sensor_calibrations(self, rows: Sequence[SensorCalibrationCreate]) -> list[UUID]:
        """Add camera calibrations to MCAP recordings. A failed batch keeps the earlier batches.

        Raises:
            ValueError: If `rows` is empty, a recording does not exist, or a component does not
                carry video frames.
            httpx.HTTPStatusError: If a component already has a calibration on the recording.
        """
        _check_rows_not_empty(rows=rows)
        ids: list[UUID] = []
        for batch in batching.batched(items=rows, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path="/sensor_calibrations:add",
                body=SensorCalibrationAddRequest(sensor_calibrations=batch).model_dump(mode="json"),
            )
            ids.extend(SensorCalibrationAddResponse.model_validate(obj=body).sensor_calibration_ids)
        return ids

    def add_static_transforms(self, rows: Sequence[StaticTransformCreate]) -> list[UUID]:
        """Add static transforms of MCAP recordings. A failed batch keeps the earlier batches.

        Raises:
            ValueError: If `rows` is empty, a frame id is empty, or a recording does not exist.
            httpx.HTTPStatusError: If an edge is already stored on the recording.
        """
        _check_rows_not_empty(rows=rows)
        ids: list[UUID] = []
        for batch in batching.batched(items=rows, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path="/static_transforms:add",
                body=StaticTransformAddRequest(static_transforms=batch).model_dump(mode="json"),
            )
            ids.extend(StaticTransformAddResponse.model_validate(obj=body).static_transform_ids)
        return ids

    def add_dynamic_transforms(self, rows: Sequence[DynamicTransformCreate]) -> list[UUID]:
        """Add dynamic transforms of MCAP recordings. A failed batch keeps the earlier batches.

        Raises:
            ValueError: If `rows` is empty, a frame id is empty, or a recording does not exist.
        """
        _check_rows_not_empty(rows=rows)
        ids: list[UUID] = []
        for batch in batching.batched(items=rows, batch_size=MAX_SAMPLE_IDS_PER_REQUEST):
            body = http_requests.post(
                client=self._client,
                path="/dynamic_transforms:add",
                body=DynamicTransformAddRequest(dynamic_transforms=batch).model_dump(mode="json"),
            )
            ids.extend(DynamicTransformAddResponse.model_validate(obj=body).dynamic_transform_ids)
        return ids

    def create_mcap_components(
        self, group_collection_id: UUID, components: Sequence[tuple[str, McapDataType]]
    ) -> None:
        """Create the MCAP component collections of a group collection, with their definitions.

        Raises:
            ValueError: If the parent does not exist or is not a group collection, if the parent
                has components, or if two components have the same name.
        """
        request = McapComponentsCreateRequest(components=list(components))
        http_requests.post(
            client=self._client,
            path=f"/collections/{group_collection_id}/mcap_components",
            body=request.model_dump(mode="json"),
        )

    def update_mcap_component_definition(
        self, collection_id: UUID, channel_id: int | None, frame_id: str | None
    ) -> None:
        """Fill the channel and the frame of an MCAP component, first write wins.

        Raises:
            ValueError: If the collection has no MCAP component definition.
        """
        request = McapDefinitionUpdateRequest(channel_id=channel_id, frame_id=frame_id)
        http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}:updateMcapDefinition",
            body=request.model_dump(mode="json"),
        )

    def create_recording(
        self, dataset_id: UUID, uri: str, recording_format: RecordingFormat
    ) -> RecordingView:
        """Add an MCAP recording to a dataset. The server does not read the file.

        Raises:
            ValueError: If the dataset does not exist, or if `uri` is not an MCAP file on the
                server or in a cloud bucket.
        """
        request = RecordingCreateRequest(uri=uri, format=recording_format)
        body = http_requests.post(
            client=self._client,
            path=f"/datasets/{dataset_id}/recordings",
            body=request.model_dump(mode="json"),
        )
        return RecordingView.model_validate(obj=body)

    def create_mcap_sequence(self, collection_id: UUID, recording_id: UUID) -> UUID:
        """Add an MCAP sequence for a recording to a sequence collection.

        Raises:
            ValueError: If the collection does not exist or is not a sequence collection, or if
                the recording does not exist or is in a different dataset.
        """
        request = McapSequenceCreateRequest(recording_id=recording_id)
        body = http_requests.post(
            client=self._client,
            path=f"/collections/{collection_id}/mcap_sequences",
            body=request.model_dump(mode="json"),
        )
        return McapSequenceCreateResponse.model_validate(obj=body).sample_id

    def set_reference_frame_ids(self, recording_id: UUID, frame_ids: Sequence[str]) -> None:
        """Set the frames the scene of an MCAP recording can be shown in, in menu order.

        Raises:
            httpx.HTTPStatusError: If the recording does not exist.
        """
        request = ReferenceFramesSetRequest(reference_frame_ids=list(frame_ids))
        http_requests.post(
            client=self._client,
            path=f"/recordings/{recording_id}:setReferenceFrames",
            body=request.model_dump(mode="json"),
        )

    def add_mcaps_from_path(  # noqa: PLR0913
        self,
        collection_id: UUID,
        path: str,
        sync_component: str,
        components: Sequence[McapComponentSpec],
        sync_rule: MatchFunction,
        limit: int | None,
        reference_frame_ids: Sequence[str] | None,
        embed: bool,
    ) -> None:
        """Index every `.mcap` recording under a path that the server can read.

        Raises:
            ValueError: If `sync_rule` is a custom function, if the options are not valid, or if
                the path does not exist on the server.
            JobFailedError: If the job fails for a different reason.
        """
        if not isinstance(sync_rule, BuiltInMatch):
            raise ValueError(
                "A custom sync rule cannot run on the server. "
                "Use ls.matching.closest or ls.matching.latest_at_or_before."
            )
        http_job.run_job(
            client=self._client,
            path=f"/collections/{collection_id}/samples:addMcapsFromPath",
            body=AddMcapsFromPathBody(
                path=path,
                sync_component=sync_component,
                components=components,
                sync_rule=sync_rule,
                limit=limit,
                reference_frame_ids=reference_frame_ids,
                embed=embed,
            ),
        )

    def add_sequence_samples(
        self, sequence_sample_id: UUID, links: Sequence[SampleSequenceLinkCreate]
    ) -> None:
        """Put groups in the slots of an MCAP sequence, in a single commit.

        Raises:
            ValueError: If the sequence or a group does not exist, or a `seq_number` is negative.
            httpx.HTTPStatusError: If a group is already in a sequence or a slot is taken.
        """
        request = SampleSequenceLinkAddRequest(links=list(links))
        http_requests.post(
            client=self._client,
            path=f"/sequences/{sequence_sample_id}/samples:add",
            body=request.model_dump(mode="json"),
            timeout=_WRITE_TIMEOUT,
        )


def _check_rows_not_empty(rows: Sequence[object]) -> None:
    # Local mode raises the same error. An empty list sends no request.
    if not rows:
        raise ValueError("rows must be non-empty.")
