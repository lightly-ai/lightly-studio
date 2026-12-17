from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.models.caption import CaptionCreate
from lightly_studio.resolvers import caption_resolver
from tests.helpers_resolvers import create_collection, create_image


def test_v1_batch_get_captions(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    (caption_id,) = caption_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        captions=[CaptionCreate(parent_sample_id=image.sample_id, text="a cat")],
    )
    body = {"parent_sample_ids": [str(image.sample_id)]}

    response = test_client.post("/api/v1/captions:batchGet", json=body)

    assert response.status_code == HTTP_STATUS_OK
    (caption,) = response.json()["captions"]
    assert (caption["sample_id"], caption["text"]) == (str(caption_id), "a cat")


def test_v1_add_captions(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    body = {"captions": [{"parent_sample_id": str(image.sample_id), "text": "a cat"}]}

    response = test_client.post(f"/api/v1/collections/{collection_id}/captions:add", json=body)

    assert response.status_code == HTTP_STATUS_CREATED
    (caption_id,) = response.json()["caption_ids"]
    (caption,) = caption_resolver.get_by_ids(session=db_session, sample_ids=[UUID(caption_id)])
    assert (caption.parent_sample_id, caption.text) == (image.sample_id, "a cat")


def test_v1_add_captions__sample_in_other_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session, collection_name="a").collection_id
    other_collection_id = create_collection(session=db_session, collection_name="b").collection_id
    image = create_image(session=db_session, collection_id=other_collection_id)
    body = {"captions": [{"parent_sample_id": str(image.sample_id), "text": "a cat"}]}

    response = test_client.post(f"/api/v1/collections/{collection_id}/captions:add", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    captions = caption_resolver.get_by_parent_sample_ids(
        session=db_session, parent_sample_ids=[image.sample_id]
    )
    assert captions == []


def test_v1_add_captions__collection_not_found(test_client: TestClient) -> None:
    collection_id = UUID("00000000-0000-0000-0000-000000000001")
    body: dict[str, list[str]] = {"captions": []}

    response = test_client.post(f"/api/v1/collections/{collection_id}/captions:add", json=body)

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_add_captions__too_many_captions(test_client: TestClient) -> None:
    collection_id = UUID("00000000-0000-0000-0000-000000000001")
    captions = [{"parent_sample_id": str(UUID(int=i)), "text": "a cat"} for i in range(1001)]

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/captions:add", json={"captions": captions}
    )

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_delete_captions(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    (caption_id,) = caption_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        captions=[CaptionCreate(parent_sample_id=image.sample_id, text="a cat")],
    )

    response = test_client.post("/api/v1/captions:delete", json={"caption_ids": [str(caption_id)]})

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    assert caption_resolver.get_by_ids(session=db_session, sample_ids=[caption_id]) == []


def test_v1_delete_captions__not_found(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    (caption_id,) = caption_resolver.create_many(
        session=db_session,
        parent_collection_id=collection_id,
        captions=[CaptionCreate(parent_sample_id=image.sample_id, text="a cat")],
    )
    caption_ids = [str(caption_id), str(UUID("00000000-0000-0000-0000-000000000001"))]

    response = test_client.post("/api/v1/captions:delete", json={"caption_ids": caption_ids})

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    (caption,) = caption_resolver.get_by_ids(session=db_session, sample_ids=[caption_id])
    assert caption.text == "a cat"
