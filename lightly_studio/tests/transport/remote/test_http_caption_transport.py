from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.caption import CaptionCreate
from lightly_studio.resolvers import caption_resolver
from lightly_studio.transport.caption_transport import CaptionTransport
from lightly_studio.transport.remote import http_caption_transport, http_requests
from lightly_studio.transport.remote.http_caption_transport import HttpCaptionTransport
from tests.helpers_resolvers import create_collection, create_image


class TestHttpCaptionTransport:
    def test_get(self, test_client: TestClient, db_session: Session, mocker: MockerFixture) -> None:
        mocker.patch.object(http_caption_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 2)
        collection_id = create_collection(session=db_session).collection_id
        captions = _create_captions(
            session=db_session, collection_id=collection_id, texts=["a", "b", "c"]
        )
        caption_ids = caption_resolver.create_many(
            session=db_session, parent_collection_id=collection_id, captions=captions
        )
        transport: CaptionTransport = HttpCaptionTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        result = transport.get(parent_sample_ids=[caption.parent_sample_id for caption in captions])

        assert sorted((c.sample_id, c.text) for c in result) == sorted(zip(caption_ids, "abc"))
        assert [call.kwargs["path"] for call in post_spy.call_args_list] == [
            "/captions:batchGet",
            "/captions:batchGet",
        ]

    def test_add(self, test_client: TestClient, db_session: Session, mocker: MockerFixture) -> None:
        mocker.patch.object(http_caption_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 2)
        collection_id = create_collection(session=db_session).collection_id
        captions = _create_captions(
            session=db_session, collection_id=collection_id, texts=["a", "b", "c"]
        )
        transport: CaptionTransport = HttpCaptionTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        caption_ids = transport.add(parent_collection_id=collection_id, captions=captions)

        added = caption_resolver.get_by_ids(session=db_session, sample_ids=caption_ids)
        assert [(c.parent_sample_id, c.text) for c in added] == [
            (caption.parent_sample_id, caption.text) for caption in captions
        ]
        assert [call.kwargs["path"] for call in post_spy.call_args_list] == [
            f"/collections/{collection_id}/captions:add",
            f"/collections/{collection_id}/captions:add",
        ]

    def test_delete(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_caption_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 2)
        collection_id = create_collection(session=db_session).collection_id
        captions = _create_captions(
            session=db_session, collection_id=collection_id, texts=["a", "b", "c"]
        )
        caption_ids = caption_resolver.create_many(
            session=db_session, parent_collection_id=collection_id, captions=captions
        )
        transport: CaptionTransport = HttpCaptionTransport(client=test_client)
        post_spy = mocker.spy(http_requests, "post")

        transport.delete(caption_ids=caption_ids)

        assert caption_resolver.get_by_ids(session=db_session, sample_ids=caption_ids) == []
        assert [call.kwargs["path"] for call in post_spy.call_args_list] == [
            "/captions:delete",
            "/captions:delete",
        ]

    def test_delete__duplicate_ids_in_two_batches(
        self, test_client: TestClient, db_session: Session, mocker: MockerFixture
    ) -> None:
        mocker.patch.object(http_caption_transport, "MAX_SAMPLE_IDS_PER_REQUEST", 2)
        collection_id = create_collection(session=db_session).collection_id
        captions = _create_captions(
            session=db_session, collection_id=collection_id, texts=["a", "b", "c"]
        )
        a_id, b_id, c_id = caption_resolver.create_many(
            session=db_session, parent_collection_id=collection_id, captions=captions
        )
        transport: CaptionTransport = HttpCaptionTransport(client=test_client)

        transport.delete(caption_ids=[a_id, b_id, a_id, c_id])

        assert caption_resolver.get_by_ids(session=db_session, sample_ids=[a_id, b_id, c_id]) == []

    def test_delete__not_found(self, test_client: TestClient) -> None:
        transport: CaptionTransport = HttpCaptionTransport(client=test_client)

        with pytest.raises(ValueError, match="Captions not found"):
            transport.delete(caption_ids=[UUID("00000000-0000-0000-0000-000000000001")])


def _create_captions(
    session: Session, collection_id: UUID, texts: Sequence[str]
) -> list[CaptionCreate]:
    """Create one image for each text. Return a caption for each image that is not stored yet."""
    return [
        CaptionCreate(
            parent_sample_id=create_image(
                session=session, collection_id=collection_id, file_path_abs=f"/{text}.png"
            ).sample_id,
            text=text,
        )
        for text in texts
    ]
