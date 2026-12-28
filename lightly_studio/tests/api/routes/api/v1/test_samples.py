from __future__ import annotations

import io
import uuid
from datetime import date
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.app import app
from lightly_studio.api.dependencies import authorization, sample_write_check
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_ACCEPTED,
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_FORBIDDEN,
    HTTP_STATUS_NO_CONTENT,
    HTTP_STATUS_NOT_FOUND,
    HTTP_STATUS_OK,
    HTTP_STATUS_UNPROCESSABLE_ENTITY,
)
from lightly_studio.jobs import job_runner
from lightly_studio.metadata import metadata_arrow
from lightly_studio.metadata.gps_coordinate import GPSCoordinate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample_query import (
    MetadataRecord,
    SampleInclude,
    SamplePage,
    SampleQueryRequest,
)
from lightly_studio.models.tag import MAX_SAMPLE_IDS_PER_REQUEST
from lightly_studio.resolvers import (
    collection_resolver,
    group_resolver,
    image_resolver,
    metadata_resolver,
    tag_resolver,
    video_resolver,
)
from lightly_studio.services.sample_services import sample_query_service
from tests.api.dependencies import helpers
from tests.api.sample_write_check.helpers import AllowAllSamples
from tests.helpers_resolvers import (
    ImageStub,
    create_annotation,
    create_annotation_label,
    create_caption,
    create_collection,
    create_image,
    create_images,
    create_tag,
)
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_with_frames

UNKNOWN_FIELD = {"table": "image", "name": "unknown"}
UNKNOWN_FIELD_FILTER = {"type": "integer_expr", "field": UNKNOWN_FIELD, "operator": ">", "value": 1}


def test_v1_query_samples__pages(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.IMAGE
    ).collection_id
    for path in ["/a.png", "/b.png", "/c.png"]:
        create_image(session=db_session, collection_id=collection_id, file_path_abs=path)
    url = f"/api/v1/collections/{collection_id}/samples:query"
    sort = [{"field": {"table": "image", "name": "file_name"}, "direction": "desc"}]

    first = test_client.post(url, json={"sort": sort, "limit": 2}).json()
    second = test_client.post(
        url, json={"sort": sort, "limit": 2, "cursor": first["next_cursor"]}
    ).json()

    assert first["sample_type"] == "image"
    assert [s["file_name"] for s in first["samples"]] == ["c.png", "b.png"]
    assert [s["file_name"] for s in second["samples"]] == ["a.png"]
    assert second["next_cursor"] is None


def test_v1_query_samples__filter_and_sort(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.IMAGE
    ).collection_id
    for path, width in [("/a.png", 10), ("/b.png", 20), ("/c.png", 30)]:
        create_image(
            session=db_session, collection_id=collection_id, file_path_abs=path, width=width
        )
    width_field = {"table": "image", "name": "width"}
    width_filter = {"type": "integer_expr", "field": width_field, "operator": ">", "value": 15}
    body = {
        "query_expr": {"match_expr": width_filter},
        "sort": [{"field": width_field, "direction": "desc"}],
    }

    response = test_client.post(f"/api/v1/collections/{collection_id}/samples:query", json=body)

    assert [s["file_name"] for s in response.json()["samples"]] == ["c.png", "b.png"]


def test_v1_query_samples__include_all(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.IMAGE
    ).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    tag = create_tag(session=db_session, collection_id=collection_id, tag_name="tag")
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[image.sample_id]
    )
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[(image.sample_id, {"gps": GPSCoordinate(lat=1.5, lon=2.5)})],
    )
    create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
    )
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    request = SampleQueryRequest(include=list(SampleInclude))

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:query",
        json=request.model_dump(mode="json"),
    )

    expected = sample_query_service.query_samples(
        session=db_session, collection_id=collection_id, request=request
    )
    assert SamplePage.model_validate(response.json()) == expected
    [sample] = expected.samples
    assert sample.tags == ["tag"]
    assert sample.metadata == MetadataRecord(
        data={"gps": {"lat": 1.5, "lon": 2.5}}, metadata_schema={"gps": "gps_coordinate"}
    )
    assert sample.captions is not None
    assert sample.annotations is not None
    assert (len(sample.captions), len(sample.annotations)) == (1, 1)


@pytest.mark.parametrize(
    ("body", "status_code"),
    [
        ({"cursor": "not a cursor"}, HTTP_STATUS_BAD_REQUEST),
        ({"limit": 1001}, HTTP_STATUS_UNPROCESSABLE_ENTITY),
        ({"cursor": "x", "offset": 1}, HTTP_STATUS_UNPROCESSABLE_ENTITY),
        ({"query_expr": {"match_expr": UNKNOWN_FIELD_FILTER}}, HTTP_STATUS_BAD_REQUEST),
        ({"sort": [{"field": UNKNOWN_FIELD}]}, HTTP_STATUS_BAD_REQUEST),
    ],
)
def test_v1_query_samples__bad_request(
    test_client: TestClient, db_session: Session, body: dict[str, object], status_code: int
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.IMAGE
    ).collection_id

    response = test_client.post(f"/api/v1/collections/{collection_id}/samples:query", json=body)

    assert response.status_code == status_code


def test_v1_query_samples__group_collection(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    group_ids = group_resolver.create_many(
        session=db_session, collection_id=group.collection_id, groups=[set(), set()]
    )
    tag = create_tag(session=db_session, collection_id=group.collection_id, tag_name="reviewed")
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[group_ids[1]]
    )
    tags_filter = {
        "type": "tags_contains_expr",
        "field": {"table": "group", "name": "tags"},
        "tag_name": "reviewed",
    }
    body = {"query_expr": {"match_expr": tags_filter}, "include": ["tags"]}

    response = test_client.post(
        f"/api/v1/collections/{group.collection_id}/samples:query", json=body
    )

    page = response.json()
    assert page["sample_type"] == "group"
    assert [(s["sample_id"], s["tags"]) for s in page["samples"]] == [
        (str(group_ids[1]), ["reviewed"])
    ]


def test_v1_query_samples__video_frame_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    # The videos have 1 and 2 frames.
    create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path="/a.mp4", duration_s=0.1, fps=10.0),
    )
    video = create_video_with_frames(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path="/b.mp4", duration_s=0.2, fps=10.0),
    )
    path_filter = {
        "type": "string_expr",
        "field": {"table": "parent_video", "name": "file_path_abs"},
        "operator": "==",
        "value": "/b.mp4",
    }
    url = f"/api/v1/collections/{video.video_frames_collection_id}/samples:query"
    body = {"query_expr": {"match_expr": path_filter}, "limit": 1}

    first = test_client.post(url, json=body).json()
    second = test_client.post(url, json={**body, "cursor": first["next_cursor"]}).json()

    assert first["sample_type"] == "video_frame"
    samples = first["samples"] + second["samples"]
    assert [(s["sample_id"], s["frame_number"], s["video"]["file_path_abs"]) for s in samples] == [
        (str(video.frame_sample_ids[0]), 0, "/b.mp4"),
        (str(video.frame_sample_ids[1]), 1, "/b.mp4"),
    ]
    assert second["next_cursor"] is None


def test_v1_query_samples__video_collection(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    for path in ["/a.mp4", "/b.mp4"]:
        create_video(session=db_session, collection_id=collection_id, video=VideoStub(path=path))
    url = f"/api/v1/collections/{collection_id}/samples:query"

    first = test_client.post(url, json={"limit": 1}).json()
    second = test_client.post(url, json={"limit": 1, "cursor": first["next_cursor"]}).json()

    assert first["sample_type"] == "video"
    file_paths = [sample["file_path_abs"] for sample in first["samples"] + second["samples"]]
    assert file_paths == ["/a.mp4", "/b.mp4"]
    assert second["next_cursor"] is None


def test_v1_query_samples__annotation_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.ANNOTATION)

    response = test_client.post(
        f"/api/v1/collections/{collection.collection_id}/samples:query", json={}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST


def test_v1_query_samples__not_found(test_client: TestClient) -> None:
    collection_id = UUID("00000000-0000-0000-0000-000000000001")

    response = test_client.post(f"/api/v1/collections/{collection_id}/samples:query", json={})

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_batch_get_samples(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    tag = create_tag(session=db_session, collection_id=collection_id, tag_name="cat")
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[b.sample_id]
    )
    metadata_resolver.bulk_update_metadata(
        session=db_session, sample_metadata=[(b.sample_id, {"score": 0.5})]
    )
    body = {
        "sample_type": "image",
        "sample_ids": [str(b.sample_id), str(UUID(int=1)), str(a.sample_id), str(b.sample_id)],
        "include": ["tags", "metadata"],
    }

    response = test_client.post("/api/v1/samples:batchGet", json=body)

    samples = response.json()["samples"]
    assert [(s["file_name"], s["tags"], s["metadata"]["data"]) for s in samples] == [
        ("b.png", ["cat"], {"score": 0.5}),
        ("a.png", [], {}),
        ("b.png", ["cat"], {"score": 0.5}),
    ]


def test_v1_batch_get_samples__empty(test_client: TestClient) -> None:
    body = {"sample_type": "image", "sample_ids": []}

    response = test_client.post("/api/v1/samples:batchGet", json=body)

    assert response.json() == {"samples": []}


@pytest.mark.parametrize(
    "body",
    [
        {"sample_type": "annotation", "sample_ids": []},
        {"sample_type": "image", "sample_ids": [str(UUID(int=i)) for i in range(1001)]},
    ],
)
def test_v1_batch_get_samples__invalid_body(
    test_client: TestClient, body: dict[str, object]
) -> None:
    response = test_client.post("/api/v1/samples:batchGet", json=body)

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_lookup_samples(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    other_collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    create_image(session=db_session, collection_id=other_collection_id, file_path_abs="/b.png")
    body = {"file_paths": ["/a.png", "/b.png", "/c.png"]}

    response = test_client.post(f"/api/v1/collections/{collection_id}/samples:lookup", json=body)

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"sample_ids": {"/a.png": str(image.sample_id)}}


def test_v1_lookup_samples__too_many_paths(test_client: TestClient) -> None:
    body = {"file_paths": [f"/{i}.png" for i in range(MAX_SAMPLE_IDS_PER_REQUEST + 1)]}

    response = test_client.post(f"/api/v1/collections/{UUID(int=1)}/samples:lookup", json=body)

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_lookup_samples__video_collection(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    body = {"file_paths": ["/a.mp4"]}

    response = test_client.post(f"/api/v1/collections/{collection_id}/samples:lookup", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": f"Collection {collection_id} is not an image collection."}


def test_v1_lookup_samples__not_found(test_client: TestClient) -> None:
    body = {"file_paths": ["/a.png"]}

    response = test_client.post(f"/api/v1/collections/{UUID(int=1)}/samples:lookup", json=body)

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_get_video_stems(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/v/clip.mp4")
    )

    response = test_client.get(f"/api/v1/collections/{collection_id}/video_stems")

    assert response.status_code == HTTP_STATUS_OK
    assert response.json() == {"sample_ids": {"clip": str(video.sample_id)}}


def test_v1_get_video_stems__duplicate_stem(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    for path in ["/a/clip.mp4", "/b/clip.avi"]:
        create_video(session=db_session, collection_id=collection_id, video=VideoStub(path=path))

    response = test_client.get(f"/api/v1/collections/{collection_id}/video_stems")

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "Duplicate video stem 'clip'" in response.json()["error"]


def test_v1_get_video_stems__not_found(test_client: TestClient) -> None:
    response = test_client.get(f"/api/v1/collections/{UUID(int=1)}/video_stems")

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_read_group_component(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    components = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.IMAGE), ("back", SampleType.IMAGE)],
    )
    image = create_image(
        session=db_session,
        collection_id=components["front"].collection_id,
        file_path_abs="/front.png",
    )
    [group_id] = group_resolver.create_many(
        session=db_session, collection_id=group.collection_id, groups=[{image.sample_id}]
    )
    url = f"/api/v1/samples/{group_id}/component"

    front_response = test_client.get(url, params={"key": "front"})
    back_response = test_client.get(url, params={"key": "back"})

    assert front_response.status_code == HTTP_STATUS_OK
    assert back_response.status_code == HTTP_STATUS_OK
    front = front_response.json()
    back = back_response.json()
    assert (front["sample_type"], front["sample"]["file_name"]) == ("image", "front.png")
    assert back == {"sample_type": "image", "sample": None}


def test_v1_read_group_component__unknown_key(test_client: TestClient, db_session: Session) -> None:
    group = create_collection(session=db_session, sample_type=SampleType.GROUP)
    collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group.collection_id,
        components=[("front", SampleType.IMAGE)],
    )
    [group_id] = group_resolver.create_many(
        session=db_session, collection_id=group.collection_id, groups=[set()]
    )

    response = test_client.get(f"/api/v1/samples/{group_id}/component", params={"key": "side"})

    assert response.status_code == HTTP_STATUS_NOT_FOUND
    assert "side" in response.json()["error"]


def test_v1_read_group_component__group_not_found(test_client: TestClient) -> None:
    response = test_client.get(f"/api/v1/samples/{uuid.uuid4()}/component", params={"key": "front"})

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_batch_get_metadata(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    other = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b.png")
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[(image.sample_id, {"location": GPSCoordinate(lat=1.5, lon=2.5)})],
    )
    body = {"sample_ids": [str(image.sample_id), str(other.sample_id)]}

    response = test_client.post("/api/v1/samples:batchGetMetadata", json=body)

    assert response.json() == {
        "metadata": {
            str(image.sample_id): {
                "data": {"location": {"lat": 1.5, "lon": 2.5}},
                "metadata_schema": {"location": "gps_coordinate"},
            }
        }
    }


def test_v1_batch_get_metadata__too_many_samples(test_client: TestClient) -> None:
    sample_ids = [str(UUID(int=i)) for i in range(1001)]

    response = test_client.post("/api/v1/samples:batchGetMetadata", json={"sample_ids": sample_ids})

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_update_metadata(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    metadata = {
        "data": {"weather": "sunny", "location": {"lat": 1.5, "lon": 2.5}},
        "metadata_schema": {"weather": "string", "location": "gps_coordinate"},
    }
    body = {"samples": [{"sample_id": str(image.sample_id), "metadata": metadata}]}

    response = test_client.post("/api/v1/samples:updateMetadata", json=body)

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    row = metadata_resolver.get_by_sample_id(session=db_session, sample_id=image.sample_id)
    assert row is not None
    assert row.get_value(key="weather") == "sunny"
    location = row.get_value(key="location")
    assert isinstance(location, GPSCoordinate)
    assert (location.lat, location.lon) == (1.5, 2.5)


def test_v1_update_metadata__type_mismatch(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    metadata_resolver.bulk_update_metadata(
        session=db_session, sample_metadata=[(image.sample_id, {"score": 0.5})]
    )
    metadata = {"data": {"score": "high"}, "metadata_schema": {"score": "string"}}
    body = {"samples": [{"sample_id": str(image.sample_id), "metadata": metadata}]}

    response = test_client.post("/api/v1/samples:updateMetadata", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    row = metadata_resolver.get_by_sample_id(session=db_session, sample_id=image.sample_id)
    assert row is not None
    assert row.get_value(key="score") == 0.5


def test_v1_update_metadata__too_many_samples(test_client: TestClient) -> None:
    samples = [{"sample_id": str(UUID(int=i)), "metadata": {}} for i in range(1001)]

    response = test_client.post("/api/v1/samples:updateMetadata", json={"samples": samples})

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_update_sample_fields(test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, width=10)
    fields = {"width": 20, "created_at": "2020-01-02T12:00:00Z", "file_path_abs": "/b.jpg"}
    body = {
        "sample_type": "image",
        "samples": [{"sample_id": str(image.sample_id), "fields": fields}],
    }

    response = test_client.post("/api/v1/samples:updateFields", json=body)

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    db_session.expire_all()
    image_in_db = image_resolver.get_by_id(session=db_session, sample_id=image.sample_id)
    assert image_in_db is not None
    assert (image_in_db.width, image_in_db.created_at.date()) == (20, date(2020, 1, 2))
    assert image_in_db.file_path_abs == "/b.jpg"


def test_v1_update_sample_fields__field_that_cannot_be_set(test_client: TestClient) -> None:
    sample = {"sample_id": str(UUID(int=1)), "fields": {"sample_id": str(UUID(int=2))}}
    body = {"sample_type": "image", "samples": [sample]}

    response = test_client.post("/api/v1/samples:updateFields", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "Samples of type 'image' cannot set ['sample_id']."}


@pytest.mark.parametrize("path", ["/secret", "/secret::a.png", "http://host/secret#a.png"])
def test_v1_update_sample_fields__not_an_image(
    test_client: TestClient, db_session: Session, path: str
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a.png")
    sample = {"sample_id": str(image.sample_id), "fields": {"file_path_abs": path}}
    body = {"sample_type": "image", "samples": [sample]}

    response = test_client.post("/api/v1/samples:updateFields", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    # The error has no path, because a path can contain credentials.
    assert response.json() == {
        "error": f"The file of sample {image.sample_id} is not an image on the server or in a "
        "cloud bucket."
    }
    db_session.expire_all()
    image_in_db = image_resolver.get_by_id(session=db_session, sample_id=image.sample_id)
    assert image_in_db is not None
    assert image_in_db.file_path_abs == "/a.png"


@pytest.mark.parametrize("path", ["/a.png", "/a.ts"])
def test_v1_update_sample_fields__not_a_video(test_client: TestClient, path: str) -> None:
    sample = {"sample_id": str(UUID(int=1)), "fields": {"file_path_abs": path}}
    body = {"sample_type": "video", "samples": [sample]}

    response = test_client.post("/api/v1/samples:updateFields", json=body)

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": f"The file of sample {UUID(int=1)} is not a video on the server or in a cloud "
        "bucket."
    }


@pytest.mark.parametrize("path", ["/b.mp4", "/b.m4v"])
def test_v1_update_sample_fields__video_path(
    test_client: TestClient, db_session: Session, path: str
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(session=db_session, collection_id=collection_id, video=VideoStub())
    sample = {"sample_id": str(video.sample_id), "fields": {"file_path_abs": path}}
    body = {"sample_type": "video", "samples": [sample]}

    response = test_client.post("/api/v1/samples:updateFields", json=body)

    assert response.status_code == HTTP_STATUS_NO_CONTENT
    db_session.expire_all()
    video_in_db = video_resolver.get_by_id(session=db_session, sample_id=video.sample_id)
    assert video_in_db is not None
    assert video_in_db.file_path_abs == path


def test_v1_update_sample_fields__no_fields(test_client: TestClient) -> None:
    body = {"sample_type": "image", "samples": [{"sample_id": str(UUID(int=1)), "fields": {}}]}

    response = test_client.post("/api/v1/samples:updateFields", json=body)

    assert response.status_code == HTTP_STATUS_UNPROCESSABLE_ENTITY


def test_v1_query_metadata(media_test_client: TestClient, db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b")
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[
            (image_a.sample_id, {"gps": GPSCoordinate(lat=1.0, lon=2.0)}),
            (image_b.sample_id, {"weather": "sunny"}),
        ],
    )
    sort_by_file_name = {"field": {"table": "image", "name": "file_name"}, "direction": "desc"}

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/metadata:query",
        json={"request": {"sort": [sort_by_file_name]}, "limit": None},
    )

    assert response.status_code == HTTP_STATUS_OK
    assert response.headers["content-type"] == "application/vnd.apache.arrow.stream"
    metadata = metadata_arrow.read_batches(source=io.BytesIO(response.content))
    assert list(metadata) == [image_b.sample_id, image_a.sample_id]
    assert metadata[image_b.sample_id] == {"weather": "sunny"}
    gps = metadata[image_a.sample_id]["gps"]
    assert isinstance(gps, GPSCoordinate)
    assert gps.as_dict() == {"lat": 1.0, "lon": 2.0}


def test_v1_query_metadata__unsupported_sample_type(
    media_test_client: TestClient, db_session: Session
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id

    response = media_test_client.post(
        f"/api/v1/collections/{collection_id}/metadata:query", json={"request": {}}
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {
        "error": "The sample query does not support samples of type annotation."
    }


def test_v1_query_metadata__unknown_collection(media_test_client: TestClient) -> None:
    response = media_test_client.post(
        f"/api/v1/collections/{uuid.uuid4()}/metadata:query", json={"request": {}}
    )

    assert response.status_code == HTTP_STATUS_NOT_FOUND


def test_v1_run_sampling(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    job_id = uuid.uuid4()
    runner = mocker.MagicMock()
    runner.submit.return_value = job_id
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    config = {
        "collection_id": str(collection_id),
        "n_samples_to_select": 2,
        "sampling_result_tag_name": "selected",
        "strategies": [
            {"strength": 1.0, "strategy_name": "diversity", "embedding_model_name": None}
        ],
        "preselected_tag_name": None,
        "selected_sequence_length": None,
    }

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:runSampling",
        json={"config": config, "request": {"offset": 1}, "limit": 10},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    assert response.json() == {"job_id": str(job_id)}
    runner.submit.assert_called_once()
    assert runner.submit.call_args.kwargs["job_name"] == "sampling"
    job_input = runner.submit.call_args.kwargs["job_input"]
    assert job_input["collection_id"] == str(collection_id)
    assert job_input["config"] == config
    assert job_input["request"]["offset"] == 1
    assert job_input["limit"] == 10
    assert job_input["checked_sample_ids"] is None


def test_v1_run_sampling__gives_the_checked_samples_to_the_job(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="a.png"), ImageStub(path="b.png")],
    )
    runner = mocker.MagicMock()
    runner.submit.return_value = uuid.uuid4()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    app.dependency_overrides[sample_write_check.get_sample_write_check] = AllowAllSamples

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:runSampling",
        json={
            "config": _sampling_config(collection_id=collection_id),
            "request": {"offset": 1},
        },
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    job_input = runner.submit.call_args.kwargs["job_input"]
    assert job_input["checked_sample_ids"] == [str(images[1].sample_id)]


def test_v1_run_sampling__gives_the_checked_videos_to_the_job(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video = create_video(session=db_session, collection_id=collection_id, video=VideoStub())
    runner = mocker.MagicMock()
    runner.submit.return_value = uuid.uuid4()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner
    app.dependency_overrides[sample_write_check.get_sample_write_check] = AllowAllSamples

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:runSampling",
        json={"config": _sampling_config(collection_id=collection_id), "request": {}},
    )

    assert response.status_code == HTTP_STATUS_ACCEPTED
    job_input = runner.submit.call_args.kwargs["job_input"]
    assert job_input["checked_sample_ids"] == [str(video.sample_id)]


def test_v1_run_sampling__config_of_other_collection(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:runSampling",
        json={"config": _sampling_config(collection_id=uuid.uuid4()), "request": {}},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert response.json() == {"error": "The sampling config must have the collection of the path."}
    runner.submit.assert_not_called()


def test_v1_run_sampling__annotation_collection(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id
    runner = mocker.MagicMock()
    app.dependency_overrides[job_runner.get_job_runner] = lambda: runner

    response = test_client.post(
        f"/api/v1/collections/{collection_id}/samples:runSampling",
        json={"config": _sampling_config(collection_id=collection_id), "request": {}},
    )

    assert response.status_code == HTTP_STATUS_BAD_REQUEST
    assert "is not an image, video, video frame or group collection" in response.json()["error"]
    runner.submit.assert_not_called()


def test_v1_run_sampling__forbidden(test_client: TestClient) -> None:
    app.dependency_overrides[authorization.get_policy] = helpers.get_deny_all_policy

    response = test_client.post(f"/api/v1/collections/{uuid.uuid4()}/samples:runSampling", json={})

    assert response.status_code == HTTP_STATUS_FORBIDDEN
    assert response.json() == {"error": "The action 'sampling.run' is not allowed."}


def _sampling_config(collection_id: UUID) -> dict[str, object]:
    return {
        "collection_id": str(collection_id),
        "n_samples_to_select": 2,
        "sampling_result_tag_name": "selected",
        "strategies": [{"strategy_name": "diversity"}],
    }
