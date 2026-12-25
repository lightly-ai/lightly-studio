from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_CREATED,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
)
from lightly_studio.resolvers import (
    tag_resolver,
)
from tests.helpers_resolvers import (
    ImageStub,
    create_caption,
    create_collection,
    create_image,
    create_images,
    create_tag,
)


def test_read_samples__get_all(
    db_session: Session,
    test_client: TestClient,
) -> None:
    # Create samples
    collection_id = create_collection(session=db_session).collection_id
    samples = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="sample1.jpg"), ImageStub(path="sample2.jpg")],
    )
    # Sort samples by (created_at, sample_id) to match the expected order
    samples.sort(key=lambda x: (x.created_at, x.sample_id))

    # Call the API
    json_body: dict[str, Any] = {"filters": {}}
    response = test_client.post(f"/api/collections/{collection_id}/samples/list", json=json_body)
    assert response.status_code == HTTP_STATUS_OK

    # Assert the response
    assert response.json()["total_count"] == 2
    response_samples = response.json()["data"]
    assert len(response_samples) == 2
    assert response_samples[0]["sample_id"] == str(samples[0].sample_id)
    assert response_samples[1]["sample_id"] == str(samples[1].sample_id)


def test_read_samples__get_all_empty(
    db_session: Session,
    test_client: TestClient,
) -> None:
    collection_id = create_collection(session=db_session).collection_id

    # Call the API
    json_body: dict[str, Any] = {"filters": {}}
    response = test_client.post(f"/api/collections/{collection_id}/samples/list", json=json_body)
    assert response.status_code == HTTP_STATUS_OK

    # Assert the response
    assert response.json()["total_count"] == 0
    assert len(response.json()["data"]) == 0


def test_read_samples__pagination(
    db_session: Session,
    test_client: TestClient,
) -> None:
    # Create samples
    collection_id = create_collection(session=db_session).collection_id

    samples = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="sample1.jpg"),
            ImageStub(path="sample2.jpg"),
            ImageStub(path="sample3.jpg"),
            ImageStub(path="sample4.jpg"),
        ],
    )
    # Sort samples by (created_at, sample_id) to match the expected order
    samples.sort(key=lambda x: (x.created_at, x.sample_id))

    # Call the API
    json_body: dict[str, Any] = {"filters": {}}
    response = test_client.post(
        f"/api/collections/{collection_id}/samples/list",
        params={"cursor": 1, "limit": 2},
        json=json_body,
    )
    assert response.status_code == HTTP_STATUS_OK

    # Assert the response
    assert response.json()["total_count"] == 4
    response_samples = response.json()["data"]
    assert len(response_samples) == 2
    assert response_samples[0]["sample_id"] == str(samples[1].sample_id)
    assert response_samples[1]["sample_id"] == str(samples[2].sample_id)


def test_read_samples__filters(
    db_session: Session,
    test_client: TestClient,
) -> None:
    # Create samples
    collection_id = create_collection(session=db_session).collection_id
    samples = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="sample1.jpg"),
            ImageStub(path="sample2.jpg"),
            ImageStub(path="sample3.jpg"),
            ImageStub(path="sample4.jpg"),
        ],
    )

    # Call the API
    json_body = {
        "filters": {
            "sample_ids": [str(samples[1].sample_id), str(samples[3].sample_id)],
        }
    }
    response = test_client.post(f"/api/collections/{collection_id}/samples/list", json=json_body)
    assert response.status_code == HTTP_STATUS_OK

    # Assert the response
    assert response.json()["total_count"] == 2
    response_samples = response.json()["data"]
    assert len(response_samples) == 2
    assert {response_samples[0]["sample_id"], response_samples[1]["sample_id"]} == {
        str(samples[1].sample_id),
        str(samples[3].sample_id),
    }


def test_add_tag_to_sample_calls_add_tag_to_sample(
    db_session: Session,
    test_client: TestClient,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    tag = create_tag(session=db_session, collection_id=collection_id)
    sample_id = image.sample_id
    tag_id = tag.tag_id

    assert len(image.sample.tags) == 0

    # Make the request to add sample to a tag
    response = test_client.post(
        f"/api/collections/{collection_id}/samples/{sample_id}/tag/{tag_id}"
    )

    # Assert the response
    assert response.status_code == HTTP_STATUS_CREATED

    # Assert that the tag was added
    assert len(image.sample.tags) == 1


def test_remove_tag_from_sample_calls_remove_tag_from_sample(
    db_session: Session,
    test_client: TestClient,
) -> None:
    collection = create_collection(session=db_session)
    collection_id = collection.collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    sample_id = image.sample_id
    tag = create_tag(session=db_session, collection_id=collection_id)
    tag_id = tag.tag_id

    tag_resolver.add_tag_to_sample(session=db_session, tag_id=tag_id, sample=image.sample)
    assert len(image.sample.tags) == 1

    # Make the request to add sample to a tag
    response = test_client.delete(
        f"/api/collections/{collection_id}/samples/{sample_id}/tag/{tag_id}"
    )

    # Assert the response
    assert response.status_code == HTTP_STATUS_OK

    # Assert that the tag was removed
    assert len(image.sample.tags) == 0


@pytest.mark.parametrize(("method", "is_tagged"), [("POST", False), ("DELETE", True)])
def test_sample_tag_routes__tag_of_other_collection(
    db_session: Session,
    test_client: TestClient,
    method: str,
    is_tagged: bool,
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    other_collection_id = create_collection(
        session=db_session, collection_name="other"
    ).collection_id
    image = create_image(session=db_session, collection_id=other_collection_id)
    tag = create_tag(session=db_session, collection_id=other_collection_id)
    if is_tagged:
        tag_resolver.add_tag_to_sample(session=db_session, tag_id=tag.tag_id, sample=image.sample)

    response = test_client.request(
        method=method,
        url=f"/api/collections/{collection_id}/samples/{image.sample_id}/tag/{tag.tag_id}",
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {
        "error": f"Tag {tag.tag_id} not found in collection {collection_id}."
    }
    db_session.refresh(image.sample)
    assert bool(image.sample.tags) == is_tagged


@pytest.mark.parametrize("method", ["POST", "DELETE"])
def test_sample_tag_routes__unknown_sample(
    db_session: Session, test_client: TestClient, method: str
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    tag = create_tag(session=db_session, collection_id=collection_id)
    sample_id = uuid4()

    response = test_client.request(
        method=method,
        url=f"/api/collections/{collection_id}/samples/{sample_id}/tag/{tag.tag_id}",
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert response.json() == {"error": f"Sample {sample_id} not found."}


def test_read_samples__total_caption_count(
    db_session: Session,
    test_client: TestClient,
) -> None:
    # Create one sample with two captions and one sample without captions
    collection_id = create_collection(session=db_session).collection_id
    samples = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="sample1.jpg"), ImageStub(path="sample2.jpg")],
    )
    create_caption(
        session=db_session,
        collection_id=collection_id,
        parent_sample_id=samples[0].sample_id,
        text="first caption",
    )
    create_caption(
        session=db_session,
        collection_id=collection_id,
        parent_sample_id=samples[0].sample_id,
        text="second caption",
    )

    # Call the API
    json_body: dict[str, Any] = {"filters": {"has_captions": True}}
    response = test_client.post(f"/api/collections/{collection_id}/samples/list", json=json_body)
    assert response.status_code == HTTP_STATUS_OK

    # Assert the response counts the captions, not the samples
    assert response.json()["total_count"] == 1
    assert response.json()["total_caption_count"] == 2
