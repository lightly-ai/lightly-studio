"""Tests that every route that writes to samples calls the sample write check first."""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any, NamedTuple
from uuid import UUID, uuid4

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.api import app as app_module
from lightly_studio.api.dependencies import sample_write_check
from lightly_studio.api.dependencies.authorization import Action, ActionBase
from lightly_studio.api.dependencies.sample_write_check import SampleWriteCheck
from lightly_studio.api.replaceable import Replaceable
from lightly_studio.api.routes.api.status import HTTP_STATUS_CREATED, HTTP_STATUS_FORBIDDEN
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import annotation_resolver, object_track_resolver, tag_resolver
from tests import helpers_resolvers
from tests.api.annotation_listener import helpers as annotation_helpers
from tests.api.sample_write_check.helpers import DenyAllSamples
from tests.helpers_resolvers import create_collection, create_image
from tests.services.recording_service import sequence_track_helpers

_CHECKED_ACTIONS = {
    Action.ANNOTATION_WRITE,
    Action.CAPTION_WRITE,
    Action.SAMPLING_RUN,
    Action.TAG_WRITE,
}

# The routes that check one of these actions but never write to a sample.
_ROUTES_WITHOUT_SAMPLE_WRITES = {
    # Assisted labeling returns previews and saves nothing.
    "POST /api/annotate/interactive",
    "POST /api/annotate/instances",
    "POST /api/annotate/models/predict",
    # Creates and deletes only object tracks that have no annotations.
    "POST /api/v1/object_tracks:create",
    "POST /api/v1/object_tracks:deleteEmpty",
    # Return sample IDs and counts and save nothing.
    "POST /api/collections/{collection_id}/sampling/preview",
    "POST /api/collections/{collection_id}/sampling/preselection/{tag_id}",
    # Changes the tag itself, for all its samples.
    "PATCH /api/collections/{collection_id}/tags/{tag_id}",
    "DELETE /api/collections/{collection_id}/tags/{tag_id}",
}


class _Request(NamedTuple):
    """A request, and the names of the samples that its route must check."""

    method: str
    path: str
    body: Any
    samples: set[str]


_ANNOTATION = "/api/collections/{collection}/annotations"
_TAGS = "/api/collections/{collection}/tags"
_V1 = "/api/v1/collections/{collection}"
_BOX = {"annotation_label_id": "{label}", "annotation_type": "object_detection"}
_SHAPE = {"x": 1, "y": 2, "width": 3, "height": 4}
_BY_CLASS = {"filter_type": "annotations", "annotation_label_ids": ["{label}"]}
_SPLITS = [{"tag_name": "train", "relative_size": 1}, {"tag_name": "val", "relative_size": 1}]

_ANNOTATION_REQUESTS: list[_Request] = [
    _Request("POST", _ANNOTATION, {**_BOX, "parent_sample_id": "{image}"}, {"image"}),
    _Request("DELETE", f"{_ANNOTATION}/{{box}}", None, {"image"}),
    # A new shape changes one box. A new class changes each box of the track.
    _Request(
        "PUT",
        _ANNOTATION,
        [{"annotation_id": "{box}", "collection_id": "{collection}", "bounding_box": _SHAPE}],
        {"image"},
    ),
    _Request(
        "PUT",
        _ANNOTATION,
        [{"annotation_id": "{box}", "collection_id": "{collection}", "label_name": "dog"}],
        {"image", "track_image"},
    ),
    _Request(
        "PUT",
        _ANNOTATION,
        [
            {
                "annotation_id": "{free_box}",
                "collection_id": "{collection}",
                "label_name": "dog",
                "object_track_id": "{track}",
            }
        ],
        {"free_image", "image", "track_image"},
    ),
    # Only `free_box` gets a class, so the track of `box` does not change.
    _Request(
        "PUT",
        _ANNOTATION,
        [
            {"annotation_id": "{free_box}", "collection_id": "{collection}", "label_name": "dog"},
            {"annotation_id": "{box}", "collection_id": "{collection}", "bounding_box": _SHAPE},
        ],
        {"free_image", "image"},
    ),
    # The first update moves `free_box` to the track that the second update relabels.
    _Request(
        "PUT",
        _ANNOTATION,
        [
            {
                "annotation_id": "{free_box}",
                "collection_id": "{collection}",
                "object_track_id": "{track}",
            },
            {"annotation_id": "{free_box}", "collection_id": "{collection}", "label_name": "dog"},
        ],
        {"free_image", "image", "track_image"},
    ),
    _Request("POST", f"{_ANNOTATION}/bulk_delete", {"annotation_ids": ["{box}"]}, {"image"}),
    _Request(
        "POST",
        "/api/collections/{source}/annotations/bulk_delete_by_filter",
        {"filter": _BY_CLASS},
        {"image"},
    ),
    _Request(
        "POST",
        f"{_ANNOTATION}/bulk_relabel",
        {"annotation_ids": ["{box}"], "label_name": "dog"},
        {"image", "track_image"},
    ),
    _Request(
        "POST",
        "/api/collections/{source}/annotations/bulk_relabel_by_filter",
        {"filter": _BY_CLASS, "label_name": "dog"},
        {"image", "track_image"},
    ),
    _Request(
        "POST",
        f"{_ANNOTATION}/classifications/bulk_create",
        {"sample_ids": ["{image}"], "class_name": "day"},
        {"image"},
    ),
    _Request(
        "POST",
        f"{_ANNOTATION}/classifications/bulk_create_by_filter",
        {"filter": {"filter_type": "image"}, "class_name": "day"},
        {"image", "track_image", "free_image"},
    ),
    _Request(
        "PATCH",
        "/api/datasets/{dataset}/tracks/{parent_track}",
        {"parent_object_track_id": None},
        {"image", "track_image"},
    ),
    _Request(
        "POST",
        f"{_V1}/annotations:create",
        {
            "annotations": [{**_BOX, **_SHAPE, "parent_sample_id": "{image}"}],
            "collection_name": "boxes",
            "covered_sample_ids": ["{free_image}"],
        },
        {"image", "free_image"},
    ),
    _Request("POST", "/api/v1/annotations:delete", {"annotation_ids": ["{box}"]}, {"image"}),
    _Request("POST", "/api/v1/annotations/{box}:updateBoundingBox", _SHAPE, {"image"}),
    _Request(
        "POST",
        "/api/v1/annotations/{box}:updateSegmentationMask",
        {"segmentation_mask": [0, 4]},
        {"image"},
    ),
    _Request(
        "POST",
        "/api/v1/annotations/{box}:updatePolygons",
        {"polygons": [[[0, 0], [4, 0], [4, 4]]]},
        {"image"},
    ),
]

_CAPTION_REQUESTS: list[_Request] = [
    _Request(
        "POST",
        "/api/collections/{collection}/captions",
        {"parent_sample_id": "{image}", "text": "a cat"},
        {"image"},
    ),
    _Request(
        "PUT", "/api/collections/{collection}/captions/{caption}", {"text": "a cat"}, {"image"}
    ),
    _Request("DELETE", "/api/collections/{collection}/captions/{caption}", None, {"image"}),
    _Request(
        "POST",
        f"{_V1}/captions:add",
        {"captions": [{"parent_sample_id": "{image}", "text": "a cat"}]},
        {"image"},
    ),
    _Request("POST", "/api/v1/captions:delete", {"caption_ids": ["{caption}"]}, {"image"}),
]

_TAG_REQUESTS: list[_Request] = [
    _Request("POST", _TAGS, {"name": "new", "sample_ids": ["{image}"]}, {"image"}),
    _Request(
        "POST", f"{_TAGS}/with_samples", {"name": "new", "sample_ids": ["{image}"]}, {"image"}
    ),
    _Request(
        "POST",
        f"{_TAGS}/with_samples_by_filter",
        {"name": "new", "filter": {"filter_type": "image"}},
        {"image", "track_image", "free_image"},
    ),
    _Request("POST", f"{_TAGS}/{{tag}}/add/samples", {"sample_ids": ["{image}"]}, {"image"}),
    _Request(
        "POST",
        f"{_TAGS}/{{tag}}/add/samples_by_filter",
        {"filter": {"filter_type": "image"}},
        {"image", "track_image", "free_image"},
    ),
    _Request("DELETE", f"{_TAGS}/{{tag}}/remove/samples", {"sample_ids": ["{image}"]}, {"image"}),
    _Request("POST", f"{_TAGS}/split", {"splits": _SPLITS}, {"image", "track_image", "free_image"}),
    _Request("POST", "/api/collections/{collection}/samples/{image}/tag/{tag}", None, {"image"}),
    _Request("DELETE", "/api/collections/{collection}/samples/{image}/tag/{tag}", None, {"image"}),
    _Request("POST", f"{_V1}/tags:add", {"tag_name": "new", "sample_ids": ["{image}"]}, {"image"}),
    _Request(
        "POST", f"{_V1}/tags:remove", {"tag_name": "old", "sample_ids": ["{image}"]}, {"image"}
    ),
    _Request(
        "POST",
        f"{_V1}/tags:addFromDirectories",
        {"path": "/", "sample_ids": ["{image}"], "tag_depth": 0},
        {"image"},
    ),
    _Request(
        "POST",
        f"{_V1}/tags:split",
        {"sample_ids": ["{image}"], "tag_sizes": {"train": 1, "val": 1}},
        {"image"},
    ),
]

_DIVERSITY = [{"strategy_name": "diversity"}]
_SAMPLING_REQUESTS: list[_Request] = [
    # The sampling can tag each candidate.
    _Request(
        "POST",
        "/api/collections/{collection}/sampling",
        {"n_samples_to_select": 1, "strategies": _DIVERSITY, "sampling_result_tag_name": "new"},
        {"image", "track_image", "free_image"},
    ),
    # Without a selection, only the samples of the preselected tag get the new tag.
    _Request(
        "POST",
        "/api/collections/{collection}/sampling",
        {
            "n_samples_to_select": 0,
            "strategies": _DIVERSITY,
            "sampling_result_tag_name": "new",
            "preselected_tag_id": "{tag}",
            "expected_preselected_count": 1,
        },
        {"image"},
    ),
    _Request(
        "POST",
        f"{_V1}/samples:runSampling",
        {
            "config": {
                "collection_id": "{collection}",
                "n_samples_to_select": 1,
                "sampling_result_tag_name": "new",
                "strategies": _DIVERSITY,
            },
            "request": {},
        },
        {"image", "track_image", "free_image"},
    ),
]


@dataclass
class _Setup:
    client: TestClient
    write_check: DenyAllSamples
    ids: dict[str, UUID]


@pytest.fixture
def write_check() -> DenyAllSamples:
    return DenyAllSamples()


@pytest.fixture
def client(db_session: Session, write_check: DenyAllSamples) -> TestClient:
    return _create_client(session=db_session, write_check=write_check)


@pytest.fixture
def setup(client: TestClient, db_session: Session, write_check: DenyAllSamples) -> _Setup:
    """Three images with a box each. The boxes of two images are in one object track.

    The image `image` also has a caption and a tag. The track has a parent track.
    """
    collection_id, image_id, box_id = annotation_helpers.create_box(session=db_session)
    track_image_id, track_box_id = annotation_helpers.add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/b.png", label_name="bird"
    )
    free_image_id, free_box_id = annotation_helpers.add_box(
        session=db_session, collection_id=collection_id, file_path_abs="/c.png", label_name="cow"
    )
    box = annotation_resolver.get_by_id(session=db_session, annotation_id=box_id)
    assert box is not None
    # A change of the track replaces the box, so read its fields first.
    source_id = box.annotation_collection_id
    label_id = box.annotation_label_id
    dataset_id = box.annotation_label.dataset_id
    parent_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=dataset_id)],
    )[0]
    track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(
                object_track_number=2,
                dataset_id=dataset_id,
                parent_object_track_id=parent_track_id,
            )
        ],
    )[0]
    for annotation_id in (box_id, track_box_id):
        object_track_resolver.add_annotation_to_object_track(
            session=db_session, annotation_id=annotation_id, object_track_id=track_id
        )
    caption = helpers_resolvers.create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image_id
    )
    tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="old"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=[image_id]
    )
    return _Setup(
        client=client,
        write_check=write_check,
        ids={
            "collection": collection_id,
            "source": source_id,
            "dataset": dataset_id,
            "label": label_id,
            "image": image_id,
            "box": box_id,
            "track_image": track_image_id,
            "free_image": free_image_id,
            "free_box": free_box_id,
            "track": track_id,
            "parent_track": parent_track_id,
            "caption": caption.sample_id,
            "tag": tag.tag_id,
        },
    )


def test_every_sample_write_route_depends_on_the_check() -> None:
    write_routes = {
        f"{method} {route.path}": _calls(dependant=route.dependant)
        for route in app_module.create_app().routes
        if isinstance(route, APIRoute)
        for method in route.methods
        if {getattr(call, "action", None) for call in _calls(dependant=route.dependant)}
        & _CHECKED_ACTIONS
    }

    without_check = {
        name
        for name, calls in write_routes.items()
        if sample_write_check.get_sample_write_check not in calls
    }

    assert without_check == _ROUTES_WITHOUT_SAMPLE_WRITES
    # Guards the walk itself: the app has many write routes.
    assert len(write_routes) > len(_ROUTES_WITHOUT_SAMPLE_WRITES)


@pytest.mark.parametrize("request_", _ANNOTATION_REQUESTS)
def test_annotation_routes__denied(setup: _Setup, request_: _Request) -> None:
    _assert_denied(setup=setup, request=request_, action=Action.ANNOTATION_WRITE)


@pytest.mark.parametrize("request_", _CAPTION_REQUESTS)
def test_caption_routes__denied(setup: _Setup, request_: _Request) -> None:
    _assert_denied(setup=setup, request=request_, action=Action.CAPTION_WRITE)


@pytest.mark.parametrize("request_", _TAG_REQUESTS)
def test_tag_routes__denied(setup: _Setup, request_: _Request) -> None:
    _assert_denied(setup=setup, request=request_, action=Action.TAG_WRITE)


class _AddMatchingImage:
    """Allows the write. Adds an image that the filter of the request also matches."""

    def __init__(self, collection_id: UUID) -> None:
        self._collection_id = collection_id

    def check(self, session: Session, action: ActionBase, sample_ids: Collection[UUID]) -> None:  # noqa: ARG002
        create_image(session=session, collection_id=self._collection_id, file_path_abs="/new.png")


def test_bulk_create_classifications_by_filter__writes_only_checked_samples(
    db_session: Session,
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    checked_image = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/a.png"
    )

    client = _create_client(
        session=db_session, write_check=_AddMatchingImage(collection_id=collection_id)
    )

    response = client.post(
        f"/api/collections/{collection_id}/annotations/classifications/bulk_create_by_filter",
        json={"filter": {"filter_type": "image"}, "class_name": "day"},
    )

    assert response.status_code == HTTP_STATUS_CREATED, response.text
    created_ids = [UUID(id_) for id_ in response.json()["created_annotation_ids"]]
    assert annotation_resolver.get_parent_sample_ids(
        session=db_session, annotation_ids=created_ids
    ) == {checked_image.sample_id}


def test_add_samples_to_tag_by_filter__writes_only_checked_samples(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    checked_image = create_image(
        session=db_session, collection_id=collection_id, file_path_abs="/a.png"
    )
    tag = helpers_resolvers.create_tag(session=db_session, collection_id=collection_id)
    client = _create_client(
        session=db_session, write_check=_AddMatchingImage(collection_id=collection_id)
    )

    response = client.post(
        f"/api/collections/{collection_id}/tags/{tag.tag_id}/add/samples_by_filter",
        json={"filter": {"filter_type": "image"}},
    )

    assert response.status_code == HTTP_STATUS_CREATED, response.text
    db_session.refresh(tag)
    assert [sample.sample_id for sample in tag.samples] == [checked_image.sample_id]


@pytest.mark.parametrize("request_", _SAMPLING_REQUESTS)
def test_sampling_routes__denied(setup: _Setup, request_: _Request) -> None:
    _assert_denied(setup=setup, request=request_, action=Action.TAG_WRITE)


def test_sequence_track_routes__denied(
    client: TestClient, db_session: Session, write_check: DenyAllSamples
) -> None:
    track = sequence_track_helpers.create_track(session=db_session, tick_count=3, covered=[0, 1])
    sequence_id = track.fixture.sample_id
    url = (
        f"/datasets/{track.fixture.sequence_collection.dataset_id}"
        f"/mcap-sequences/{sequence_id}/tracks"
    )
    extent = {
        "annotation_source_id": str(track.source_id),
        "start_seq_number": 0,
        "end_seq_number": 2,
    }

    responses = [
        client.post(url, json={"annotation_id": str(track.track_id)}),
        client.post(f"{url}/{track.track_id}/extend", json=extent),
        client.delete(
            f"{url}/{track.track_id}", params={"annotation_source_id": str(track.source_id)}
        ),
        client.post(
            f"{url}/{track.track_id}/apply-dimensions",
            json={
                "source_annotation_id": str(uuid4()),
                "annotation_source_id": str(track.source_id),
            },
        ),
        client.post(
            f"{url}/{track.track_id}/restore-cuboids",
            json={"annotation_source_id": str(track.source_id), "cuboids": []},
        ),
    ]

    assert [response.status_code for response in responses] == [HTTP_STATUS_FORBIDDEN] * 5
    assert write_check.calls == [(Action.ANNOTATION_WRITE, {sequence_id})] * 5


def _create_client(session: Session, write_check: SampleWriteCheck) -> TestClient:
    app = app_module.create_app(replace=Replaceable(get_sample_write_check=lambda: write_check))
    app.dependency_overrides[db_manager._session_dependency] = lambda: session
    return TestClient(app)


def _assert_denied(setup: _Setup, request: _Request, action: Action) -> None:
    response = setup.client.request(
        method=request.method,
        url=_fill(value=request.path, ids=setup.ids),
        json=_fill(value=request.body, ids=setup.ids),
    )

    assert response.status_code == HTTP_STATUS_FORBIDDEN, response.text
    assert response.json() == {"error": "You may not change these samples."}
    assert setup.write_check.calls == [(action, {setup.ids[name] for name in request.samples})]


def _fill(value: Any, ids: dict[str, UUID]) -> Any:
    """Replace each `{name}` in the strings of `value` with the ID of that name."""
    if isinstance(value, str):
        return value.format_map(ids)
    if isinstance(value, list):
        return [_fill(value=item, ids=ids) for item in value]
    if isinstance(value, dict):
        return {key: _fill(value=item, ids=ids) for key, item in value.items()}
    return value


def _calls(dependant: Dependant) -> set[Callable[..., Any]]:
    """Returns the dependency functions of `dependant`, also indirect ones."""
    calls: set[Callable[..., Any]] = set()
    for sub_dependant in dependant.dependencies:
        if sub_dependant.call is not None:
            calls.add(sub_dependant.call)
        calls |= _calls(dependant=sub_dependant)
    return calls
