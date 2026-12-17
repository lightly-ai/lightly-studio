"""Tests of the HTTP ingestion transport for the directory tags and embeddings of samples."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import tag_resolver
from lightly_studio.transport.ingestion_transport import IngestionTransport
from lightly_studio.transport.remote import http_ingestion_transport, http_requests
from lightly_studio.transport.remote.http_ingestion_transport import HttpIngestionTransport
from tests.helpers_resolvers import (
    count_sample_embeddings,
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)
from tests.resolvers.video.helpers import create_video_file


class TestHttpIngestionTransport:
    def test_add_directory_tags(self, test_client: TestClient, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        cat = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/root/cats/a.png"
        )
        dog = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/root/dogs/b.png"
        )
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transport.add_directory_tags(
            collection_id=collection_id,
            path="/root",
            sample_ids=[cat.sample_id, dog.sample_id],
            tag_depth=1,
        )

        assert tag_resolver.get_names_by_sample_ids(
            session=db_session, sample_ids=[cat.sample_id, dog.sample_id]
        ) == {cat.sample_id: ["cats"], dog.sample_id: ["dogs"]}

    def test_add_directory_tags__batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id
        cat = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/root/cats/a.png"
        )
        dog = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/root/dogs/b.png"
        )
        mocker.patch.object(http_ingestion_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 1)
        post = mocker.spy(http_requests, "post")
        transport: IngestionTransport = HttpIngestionTransport(client=test_client)

        transport.add_directory_tags(
            collection_id=collection_id,
            path="/root",
            sample_ids=[cat.sample_id, dog.sample_id],
            tag_depth=1,
        )

        assert post.call_count == 2

    def test_add_directory_tags__zero_tag_depth(self, mocker: MockerFixture) -> None:
        post = mocker.spy(http_requests, "post")
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            transport.add_directory_tags(
                collection_id=uuid4(), path="/root", sample_ids=[uuid4()], tag_depth=0
            )

        post.assert_not_called()

    def test_add_directory_tags__negative_tag_depth(self) -> None:
        with httpx.Client() as client:
            transport: IngestionTransport = HttpIngestionTransport(client=client)

            with pytest.raises(ValueError, match=r"tag_depth must be non-negative, got -1\."):
                transport.add_directory_tags(
                    collection_id=uuid4(), path="/root", sample_ids=[], tag_depth=-1
                )

    @pytest.mark.usefixtures("patch_collection")
    def test_embed_images(self, transport: HttpIngestionTransport, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(session=db_session, collection_id=collection_id)

        transport.embed_images(collection_id=collection_id, sample_ids=[image.sample_id])

        assert count_sample_embeddings(session=db_session, sample_id=image.sample_id) == 1

    @pytest.mark.usefixtures("patch_collection")
    def test_embed_videos(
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
        sample_id = video_path_to_id[str(video_path)]

        transport.embed_videos(collection_id=collection_id, sample_ids=[sample_id])

        assert count_sample_embeddings(session=db_session, sample_id=sample_id) == 1

    @pytest.mark.usefixtures("patch_collection")
    def test_embed_annotations(
        self, transport: HttpIngestionTransport, db_session: Session, tmp_path: Path
    ) -> None:
        image_size = 100
        image_path = tmp_path / "image1.png"
        Image.new("RGB", (image_size, image_size)).save(image_path)
        collection_id = create_collection(session=db_session).collection_id
        image = create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=str(image_path),
            width=image_size,
            height=image_size,
        )
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        annotation = create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_data={"x": 10, "y": 10, "width": 20, "height": 20},
        )

        transport.embed_annotations(collection_id=annotation.annotation_collection_id)

        assert count_sample_embeddings(session=db_session, sample_id=annotation.sample_id) == 1

    def test_embed_annotations__not_an_annotation_collection(
        self, transport: HttpIngestionTransport, db_session: Session
    ) -> None:
        collection_id = create_collection(session=db_session).collection_id

        with pytest.raises(ValueError, match="expected 'annotation'"):
            transport.embed_annotations(collection_id=collection_id)
