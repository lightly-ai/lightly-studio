"""Transport that calls the resolvers in the same process."""

from __future__ import annotations

from lightly_studio.transport.local.local_annotation_transport import LocalAnnotationTransport
from lightly_studio.transport.local.local_attribute_transport import LocalAttributeTransport
from lightly_studio.transport.local.local_caption_transport import LocalCaptionTransport
from lightly_studio.transport.local.local_collection_transport import LocalCollectionTransport
from lightly_studio.transport.local.local_compute_transport import LocalComputeTransport
from lightly_studio.transport.local.local_embedding_transport import LocalEmbeddingTransport
from lightly_studio.transport.local.local_export_transport import LocalExportTransport
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport
from lightly_studio.transport.local.local_labeling_model_transport import (
    LocalLabelingModelTransport,
)
from lightly_studio.transport.local.local_metadata_transport import LocalMetadataTransport
from lightly_studio.transport.local.local_sample_transport import LocalSampleTransport
from lightly_studio.transport.local.local_tag_transport import LocalTagTransport


class LocalTransport:
    """Implements `StudioTransport` against the database of `db_manager`."""

    def __init__(self) -> None:
        """Create the transports for each area."""
        self.annotations = LocalAnnotationTransport()
        self.attributes = LocalAttributeTransport()
        self.collections = LocalCollectionTransport()
        self.samples = LocalSampleTransport()
        self.tags = LocalTagTransport()
        self.ingestion = LocalIngestionTransport()
        self.metadata = LocalMetadataTransport()
        self.captions = LocalCaptionTransport()
        self.compute = LocalComputeTransport()
        self.export = LocalExportTransport()
        self.embeddings = LocalEmbeddingTransport()
        self.labeling_models = LocalLabelingModelTransport()
