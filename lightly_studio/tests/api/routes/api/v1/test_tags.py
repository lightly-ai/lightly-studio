from __future__ import annotations

import uuid
from uuid import UUID

from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.resolvers import tag_resolver
from tests.api.dependencies import helpers
from tests.helpers_resolvers import create_collection, create_image, create_tag


def test_v1_read_tag_by_name(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    tag = create_tag(session=db_session, collection_id=collection_id, tag_name="cat")
    url = f"/api/v1/collections/{collection_id}/tags"

    found = test_client.get(url, params={"name": "cat"})
    missing = test_client.get(url, params={"name": "dog"})

    assert found.json()["tag_id"] == str(tag.tag_id)
    assert missing.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_batch_get_tag_names(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    tagged = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    untagged = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    for tag_name in ["dog", "cat"]:
        tag = create_tag(session=db_session, collection_id=collection_id, tag_name=tag_name)
        tag_resolver.add_sample_ids_to_tag_id(
            session=db_session, tag_id=tag.tag_id, sample_ids=[tagged.sample_id]
        )
    sample_ids = [str(tagged.sample_id), str(untagged.sample_id)]

    response = test_client.post("/api/v1/samples:batchGetTagNames", json={"sample_ids": sample_ids})

    assert response.json() == {"tag_names": {str(tagged.sample_id): ["cat", "dog"]}}


def test_v1_batch_get_tag_names__too_many_samples(test_client: TestClient) -> None:
    sample_ids = [str(UUID(int=i)) for i in range(MAX_SAMPLE_IDS_PER_REQUEST + 1)]

    response = test_client.post("/api/v1/samples:batchGetTagNames", json={"sample_ids": sample_ids})

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_add_tag_to_samples(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    body = {"tag_name": "cat", "sample_ids": [str(image.sample_id)]}

    response = test_client.post(f"/api/v1/collections/{collection_id}/tags:add", json=body)

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    names = tag_resolver.get_names_by_sample_ids(session=db_session, sample_ids=[image.sample_id])
    assert names == {image.sample_id: ["cat"]}


def test_v1_add_tag_to_samples__sample_of_other_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    other_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=other_id)
    body = {"tag_name": "cat", "sample_ids": [str(image.sample_id)]}

    response = test_client.post(f"/api/v1/collections/{collection_id}/tags:add", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_v1_add_tag_to_samples__too_many_samples(test_client: TestClient) -> None:
    collection_id = UUID("00000000-0000-0000-0000-000000000001")
    sample_ids = [str(UUID(int=i)) for i in range(1001)]
    body = {"tag_name": "cat", "sample_ids": sample_ids}

    response = test_client.post(f"/api/v1/collections/{collection_id}/tags:add", json=body)

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_add_directory_tags(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/root/cats/small/a.png"
    )
    body = {"path": "/root", "sample_ids": [str(image.sample_id)], "tag_depth": 2}

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/tags:addFromDirectories", json=body
    )

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    names = tag_resolver.get_names_by_sample_ids(session=db_session, sample_ids=[image.sample_id])
    assert names == {image.sample_id: ["cats", "small"]}


def test_v1_add_directory_tags__negative_tag_depth(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    body = {"path": "/root", "sample_ids": [], "tag_depth": -1}

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/tags:addFromDirectories", json=body
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "tag_depth must be non-negative, got -1."}


def test_v1_add_directory_tags__sample_of_other_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    other_collection_id = create_collection(session=db_session).collection_id
    image = create_image(
        session=db_session, collection_id=other_collection_id, file_path_abs="/root/cats/a.png"
    )
    body = {"path": "/root", "sample_ids": [str(image.sample_id)], "tag_depth": 1}

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/tags:addFromDirectories", json=body
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert (
        tag_resolver.get_names_by_sample_ids(session=db_session, sample_ids=[image.sample_id]) == {}
    )


def test_v1_add_directory_tags__image_outside_path(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/other/cats/a.png"
    )
    body = {"path": "/root", "sample_ids": [str(image.sample_id)], "tag_depth": 1}

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/tags:addFromDirectories", json=body
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_v1_add_directory_tags__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy
    body = {"path": "/root", "sample_ids": [], "tag_depth": 1}

    response = test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/tags:addFromDirectories", json=body
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'tag.write' is not allowed."}


def test_v1_remove_tag_from_samples(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    tag = create_tag(session=db_session, collection_id=collection_id, tag_name="cat")
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[image.sample_id]
    )
    url = f"/api/v1/collections/{collection_id}/tags:remove"

    sample_ids = [str(image.sample_id)]

    missing = test_client.post(url, json={"tag_name": "dog", "sample_ids": sample_ids})
    names_after_missing = tag_resolver.get_names_by_sample_ids(
        session=db_session, sample_ids=[image.sample_id]
    )
    removed = test_client.post(url, json={"tag_name": "cat", "sample_ids": sample_ids})
    names_after_removed = tag_resolver.get_names_by_sample_ids(
        session=db_session, sample_ids=[image.sample_id]
    )

    assert missing.status_code == HTTP_STATUS_NO_CONTENT
    assert names_after_missing == {image.sample_id: ["cat"]}
    assert removed.status_code == HTTP_STATUS_NO_CONTENT
    assert names_after_removed == {}


def test_v1_split_samples(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    sample_ids = [
        create_image(session=db_session, collection_id=collection_id, file_path_abs=path).sample_id
        for path in ["/a.png", "/b.png", "/c.png"]
    ]
    body = {
        "sample_ids": [str(sample_id) for sample_id in sample_ids],
        "tag_sizes": {"train": 2, "test": 1},
        "seed": 7,
    }

    response = test_client.post(f"/api/v1/collections/{collection_id}/tags:split", json=body)

    assert response.json() == {"tag_counts": {"train": 2, "test": 1}}
    names = tag_resolver.get_names_by_sample_ids(session=db_session, sample_ids=sample_ids)
    assert sorted(name for tag_names in names.values() for name in tag_names) == [
        "test",
        "train",
        "train",
    ]


def test_v1_split_samples__sample_of_other_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    other_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    other = create_image(session=db_session, collection_id=other_id, file_path_abs="/b.png")
    sample_ids = [str(image.sample_id), str(other.sample_id)]
    body = {"sample_ids": sample_ids, "tag_sizes": {"train": 1, "test": 1}}

    response = test_client.post(f"/api/v1/collections/{collection_id}/tags:split", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    tag = tag_resolver.get_by_name(
        session=db_session, tag_name="train", collection_id=collection_id
    )
    assert tag is None


def test_v1_split_samples__collection_of_video_frames(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO_FRAME
    ).collection_id
    body = {"sample_ids": [str(UUID(int=1))], "tag_sizes": {"train": 1, "test": 1}}

    response = test_client.post(f"/api/v1/collections/{collection_id}/tags:split", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": "Splitting is only supported for image and video collections."
    }
