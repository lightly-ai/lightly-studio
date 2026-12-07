from __future__ import annotations

import httpx
import pytest

from lightly_studio.transport.remote.http_annotation_transport import HttpAnnotationTransport
from lightly_studio.transport.remote.http_caption_transport import HttpCaptionTransport
from lightly_studio.transport.remote.http_collection_transport import HttpCollectionTransport
from lightly_studio.transport.remote.http_export_transport import HttpExportTransport
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport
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
            assert isinstance(transport.captions, HttpCaptionTransport)
            assert isinstance(transport.collections, HttpCollectionTransport)
            assert isinstance(transport.metadata, HttpMetadataTransport)
            assert isinstance(transport.samples, HttpSampleTransport)
            assert isinstance(transport.tags, HttpTagTransport)
            assert isinstance(transport.ingestion, HttpIngestionTransport)
            assert isinstance(transport.export, HttpExportTransport)

    def test_api_url(self) -> None:
        with httpx.Client(base_url="https://studio.example.com/") as client:
            assert HttpTransport(client=client).api_url == "https://studio.example.com/"

    def test_compute__not_implemented(self) -> None:
        with httpx.Client() as client, pytest.raises(AttributeError, match=r"does not exist yet"):
            _ = HttpTransport(client=client).compute

    def test_embeddings__not_implemented(self) -> None:
        with httpx.Client() as client, pytest.raises(AttributeError, match=r"does not exist yet"):
            _ = HttpTransport(client=client).embeddings
