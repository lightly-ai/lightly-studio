"""Tests of the HTTP ingestion transport for the writes of images and videos from a list."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from sqlmodel import Session

from lightly_studio.core.file_outcome_report import FileOutcome
from lightly_studio.models.collection import SampleType
from lightly_studio.models.image import ImageCreate
from lightly_studio.resolvers import image_resolver, video_resolver
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import create_video_file


class TestHttpIngestionTransport:
    def test_add_images(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        image_path = tmp_path / "image1.jpg"
        Image.new("RGB", (10, 10)).save(image_path)
        image = ImageCreate(
            file_name="image1.jpg", file_path_abs=str(image_path), width=10, height=10
        )
        missing_image = ImageCreate(
            file_name="missing.jpg", file_path_abs=str(tmp_path / "missing.jpg"), width=1, height=1
        )

        result = transport.add_images(collection_id=collection_id, images=[image, missing_image])

        images = image_resolver.get_all_by_collection_id(
            session=db_session, collection_id=collection_id
        ).samples
        assert result.sample_ids == {str(image_path): images[0].sample_id}
        assert result.outcomes == [FileOutcome.ADDED, FileOutcome.MISSING]

    def test_add_videos(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id
        video_path = tmp_path / "video1.mp4"
        create_video_file(output_path=video_path, width=16, height=16, num_frames=2)

        video_path_to_id = transport.add_videos(
            collection_id=collection_id,
            paths=[str(video_path)],
            embed_frames=False,
            target_fps=None,
        )

        videos = video_resolver.get_all_by_collection_id(
            session=db_session, collection_id=collection_id
        ).samples
        assert video_path_to_id == {str(video_path): videos[0].sample_id}

    def test_add_videos__invalid_target_fps(
        self, transport: HttpIngestionTransport, db_session: Session
    ) -> None:
        collection_id = create_collection(
            session=db_session, sample_type=SampleType.VIDEO
        ).collection_id

        with pytest.raises(ValueError, match=r"target_fps must be greater than 0, got 0\.0\."):
            transport.add_videos(
                collection_id=collection_id, paths=[], embed_frames=False, target_fps=0
            )
