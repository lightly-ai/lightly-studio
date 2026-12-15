"""Ingestion transport that calls the v1 REST API."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

import httpx

from lightly_studio.core.create_sample import CreateSample
from lightly_studio.core.mcap.component_spec import McapComponentSpec
from lightly_studio.core.mcap.matching import BuiltInMatch, MatchFunction
from lightly_studio.models.dynamic_transform import (
    DynamicTransformAddRequest,
    DynamicTransformAddResponse,
    DynamicTransformCreate,
)
from lightly_studio.models.image import AddImagesResult, ImageCreate
from lightly_studio.models.ingestion_job import (
    AddImagesFromPathBody,
    AddMcapsFromPathBody,
    AddVideosFromPathBody,
)
from lightly_studio.models.mcap_group_component_definition import (
    McapComponentsCreateRequest,
    McapDataType,
)
from lightly_studio.models.sensor_calibration import (
    SensorCalibrationAddRequest,
    SensorCalibrationAddResponse,
    SensorCalibrationCreate,
)
from lightly_studio.models.sequence import SampleSequenceLinkCreate
from lightly_studio.models.static_transform import (
    StaticTransformAddRequest,
    StaticTransformAddResponse,
    StaticTransformCreate,
)
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.transport.remote import http_job, http_requests
from lightly_studio.utils import batching


class HttpIngestionTransport:
    """Implements `IngestionTransport` over HTTP. Only some methods are supported."""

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

        The images run through a job on the server, so that a large folder does not hit the request
        timeout.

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
        """Add images with known dimensions to a collection. Not supported over HTTP yet."""
        raise NotImplementedError("Adding images over HTTP is not supported yet.")

    def add_directory_tags(
        self, collection_id: UUID, path: str, sample_ids: Sequence[UUID], tag_depth: int
    ) -> None:
        """Tag images with the names of their folders. Not supported over HTTP yet."""
        raise NotImplementedError("Adding directory tags over HTTP is not supported yet.")

    def embed_images(self, collection_id: UUID, sample_ids: Sequence[UUID]) -> None:
        """Compute embeddings for images. Not supported over HTTP yet."""
        raise NotImplementedError("Embedding images over HTTP is not supported yet.")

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

        The videos run through a job on the server, so that a large folder does not hit the request
        timeout.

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
        """Add videos from a list of file paths to a collection. Not supported over HTTP yet."""
        raise NotImplementedError("Adding videos over HTTP is not supported yet.")

    def embed_videos(self, collection_id: UUID, sample_ids: Sequence[UUID]) -> None:
        """Compute embeddings for videos. Not supported over HTTP yet."""
        raise NotImplementedError("Embedding videos over HTTP is not supported yet.")

    def add_group_samples(
        self, collection_id: UUID, groups: Sequence[Mapping[str, CreateSample]]
    ) -> list[UUID]:
        """Add group samples to a group collection. Not supported over HTTP yet."""
        raise NotImplementedError("Adding group samples over HTTP is not supported yet.")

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
        """Update an MCAP component definition. Not supported over HTTP yet."""
        raise NotImplementedError("Updating MCAP components over HTTP is not supported yet.")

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

        The recordings run through a job on the server, so that a large folder does not hit the
        request timeout.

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
        """Put groups in the slots of an MCAP sequence. Not supported over HTTP yet."""
        raise NotImplementedError("Adding sequence samples over HTTP is not supported yet.")


def _check_rows_not_empty(rows: Sequence[object]) -> None:
    # Local mode raises the same error. An empty list sends no request.
    if not rows:
        raise ValueError("rows must be non-empty.")
