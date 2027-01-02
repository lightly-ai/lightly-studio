"""The transport that the Python API uses for all data access."""

from __future__ import annotations

from typing import Protocol

from lightly_studio.transport.annotation_transport import AnnotationTransport
from lightly_studio.transport.attribute_transport import AttributeTransport
from lightly_studio.transport.caption_transport import CaptionTransport
from lightly_studio.transport.collection_transport import CollectionTransport
from lightly_studio.transport.compute_transport import ComputeTransport
from lightly_studio.transport.embedding_transport import EmbeddingTransport
from lightly_studio.transport.export_transport import ExportTransport
from lightly_studio.transport.ingestion_transport import IngestionTransport
from lightly_studio.transport.labeling_model_transport import LabelingModelTransport
from lightly_studio.transport.metadata_transport import MetadataTransport
from lightly_studio.transport.sample_transport import SampleTransport
from lightly_studio.transport.tag_transport import TagTransport


class StudioTransport(Protocol):
    """Groups the transports for each area of the Python API.

    `LocalTransport` runs in the same process as the database. An HTTP transport will call
    the Studio backend.
    """

    @property
    def collections(self) -> CollectionTransport:
        """The transport for collections."""

    @property
    def samples(self) -> SampleTransport:
        """The transport for samples."""

    @property
    def tags(self) -> TagTransport:
        """The transport for tags."""

    @property
    def metadata(self) -> MetadataTransport:
        """The transport for metadata."""

    @property
    def captions(self) -> CaptionTransport:
        """The transport for captions."""

    @property
    def annotations(self) -> AnnotationTransport:
        """The transport for annotations."""

    @property
    def attributes(self) -> AttributeTransport:
        """The transport for attributes."""

    @property
    def ingestion(self) -> IngestionTransport:
        """The transport for ingestion."""

    @property
    def compute(self) -> ComputeTransport:
        """The transport for compute."""

    @property
    def export(self) -> ExportTransport:
        """The transport for export."""

    @property
    def embeddings(self) -> EmbeddingTransport:
        """The transport for embeddings."""

    @property
    def labeling_models(self) -> LabelingModelTransport:
        """The transport for labeling models."""
