"""Transport that calls the v1 REST API of the Studio backend."""

from __future__ import annotations

import httpx

from lightly_studio.transport.remote.http_annotation_transport import HttpAnnotationTransport
from lightly_studio.transport.remote.http_attribute_transport import HttpAttributeTransport
from lightly_studio.transport.remote.http_caption_transport import HttpCaptionTransport
from lightly_studio.transport.remote.http_collection_transport import HttpCollectionTransport
from lightly_studio.transport.remote.http_compute_transport import HttpComputeTransport
from lightly_studio.transport.remote.http_embedding_transport import HttpEmbeddingTransport
from lightly_studio.transport.remote.http_export_transport import HttpExportTransport
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport
from lightly_studio.transport.remote.http_labeling_model_transport import (
    HttpLabelingModelTransport,
)
from lightly_studio.transport.remote.http_metadata_transport import HttpMetadataTransport
from lightly_studio.transport.remote.http_sample_transport import HttpSampleTransport
from lightly_studio.transport.remote.http_tag_transport import HttpTagTransport


class HttpTransport:
    """Implements `StudioTransport` over HTTP."""

    def __init__(self, client: httpx.Client) -> None:
        """Create the transports for each area.

        Args:
            client: The HTTP client. Its base URL is the Studio backend, and it sends the
                authorization header.
        """
        self._client = client
        self.annotations = HttpAnnotationTransport(client=client)
        self.attributes = HttpAttributeTransport(client=client)
        self.captions = HttpCaptionTransport(client=client)
        self.collections = HttpCollectionTransport(client=client)
        self.metadata = HttpMetadataTransport(client=client)
        self.samples = HttpSampleTransport(client=client)
        self.tags = HttpTagTransport(client=client)
        self.ingestion = HttpIngestionTransport(client=client)
        self.export = HttpExportTransport(client=client)
        self.embeddings = HttpEmbeddingTransport(client=client)
        self.compute = HttpComputeTransport(client=client)
        self.labeling_models = HttpLabelingModelTransport(client=client)

    @property
    def api_url(self) -> str:
        """The URL of the Studio backend."""
        return str(self._client.base_url)
