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
from lightly_studio.transport.remote.http_transport import HttpTransport
from lightly_studio.transport.studio_transport import StudioTransport


class TestHttpTransport:
    def test_areas(self) -> None:
        with httpx.Client() as client:
            transport: StudioTransport = HttpTransport(client=client)

            assert isinstance(transport.annotations, HttpAnnotationTransport)
            assert isinstance(transport.attributes, HttpAttributeTransport)
            assert isinstance(transport.captions, HttpCaptionTransport)
            assert isinstance(transport.collections, HttpCollectionTransport)
            assert isinstance(transport.metadata, HttpMetadataTransport)
            assert isinstance(transport.samples, HttpSampleTransport)
            assert isinstance(transport.tags, HttpTagTransport)
            assert isinstance(transport.ingestion, HttpIngestionTransport)
            assert isinstance(transport.export, HttpExportTransport)
            assert isinstance(transport.embeddings, HttpEmbeddingTransport)
            assert isinstance(transport.compute, HttpComputeTransport)
            assert isinstance(transport.labeling_models, HttpLabelingModelTransport)

    def test_api_url(self) -> None:
        with httpx.Client(base_url="https://studio.example.com/") as client:
            assert HttpTransport(client=client).api_url == "https://studio.example.com/"
