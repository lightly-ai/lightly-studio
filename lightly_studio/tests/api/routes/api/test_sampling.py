"""Test sampling API endpoints."""

from __future__ import annotations

from collections import Counter
from typing import NamedTuple
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuard
from lightly_studio.api.routes.api import sampling as sampling_api
from lightly_studio.metadata import compute_typicality
from lightly_studio.models.collection import SampleType
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.resolvers import (
    annotation_label_resolver,
    annotation_resolver,
    image_resolver,
    mcap_group_sequence_resolver,
    metadata_resolver,
    recording_resolver,
    tag_resolver,
    video_resolver,
)
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.mcap_group_sequence_resolver.mcap_sequence_filter import (
    McapSequenceFilter,
)
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from lightly_studio.resolvers.video_resolver.video_filter import VideoFilter
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import EmbeddingDiversityStrategy
from lightly_studio.sampling.sampling_via_db import SamplingResult
from lightly_studio.services import sampling_metadata
from tests import helpers_resolvers
from tests.helpers_resolvers import ImageStub
from tests.resolvers.video import helpers as video_helpers
from tests.sampling import helpers_sampling


def test_create_combination_sampling__diversity_success(
    test_client: TestClient, db_session: Session
) -> None:
    """Test successful diversity sampling."""
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=10, embedding_model_names=["test_embedding_model"]
    )

    request_data = _sampling_request_data(
        n_samples_to_select=3,
        sampling_result_tag_name="test_combination_sampling",
        preselected_tag_id=None,
    )

    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)

    assert response.status_code == 200
    assert response.json() == {"n_samples_without_embedding": 0, "n_samples_selected": 3}

    # Verify tag was created with correct samples
    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="test_combination_sampling", collection_id=collection_id
    )
    assert created_tag is not None

    # Verify correct number of samples were selected
    tag_filter = ImageFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=tag_filter
    )
    assert len(result.samples) == 3


def test_create_combination_sampling__returns_count_without_embedding(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=3, embedding_model_names=["test_embedding_model"]
    )
    helpers_resolvers.create_image(
        session=db_session, collection_id=collection_id, file_path_abs="no_embedding.jpg"
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json=_sampling_request_data(
            n_samples_to_select=4, sampling_result_tag_name="result", preselected_tag_id=None
        ),
    )

    assert response.status_code == 200, response.text
    assert response.json() == {"n_samples_without_embedding": 1, "n_samples_selected": 3}


def test_create_combination_sampling__preselected_tag(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=10, embedding_model_names=["test_embedding_model"]
    )
    sample_ids = list(
        image_resolver.get_sample_ids(session=db_session, collection_id=collection_id)
    )
    preselected_tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="growing_batch"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session,
        tag_id=preselected_tag.tag_id,
        sample_ids=sample_ids[:2],
    )

    request = _sampling_request_data(
        n_samples_to_select=3,
        sampling_result_tag_name="growing_batch",
        preselected_tag_id=preselected_tag.tag_id,
    )
    url = f"/api/collections/{collection_id}/sampling"
    conflict = test_client.post(url, json={**request, "require_new_tag": True})
    assert conflict.status_code == 400
    assert set(
        tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=preselected_tag.tag_id)
    ) == set(sample_ids[:2])

    response = test_client.post(url, json=request)
    assert response.status_code == 200
    result_ids = tag_resolver.get_sample_ids_by_tag_id(
        session=db_session, tag_id=preselected_tag.tag_id
    )
    assert len(result_ids) == 5
    assert set(sample_ids[:2]).issubset(result_ids)


class _RetainedSelection(NamedTuple):
    collection_id: UUID
    tag_id: UUID
    sample_ids: list[UUID]

    def url(self, endpoint: str) -> str:
        return f"/api/collections/{self.collection_id}/{endpoint}"

    def request(self, additions: int) -> dict[str, object]:
        return _sampling_request_data(
            n_samples_to_select=additions,
            sampling_result_tag_name="copy",
            preselected_tag_id=self.tag_id,
        )


@pytest.fixture
def retained_selection(db_session: Session) -> _RetainedSelection:
    collection = helpers_resolvers.create_collection(session=db_session)
    images = helpers_resolvers.create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path="a.jpg"), ImageStub(path="b.jpg"), ImageStub(path="c.jpg")],
    )
    retained = [images[0].sample_id, images[1].sample_id]
    tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection.collection_id, tag_name="kept"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=retained
    )
    return _RetainedSelection(collection.collection_id, tag.tag_id, retained)


def test_expected_size_with_invalid_tag_reports_uuid_error() -> None:
    body = _sampling_request_data(
        n_samples_to_select=1, sampling_result_tag_name="copy", preselected_tag_id=None
    )
    with pytest.raises(ValidationError) as error:
        sampling_api.SamplingPreviewRequest.model_validate(
            {**body, "preselected_tag_id": "invalid", "expected_preselected_count": 1}
        )
    assert [(item["loc"], item["type"]) for item in error.value.errors()] == [
        (("preselected_tag_id",), "uuid_parsing")
    ]


@pytest.mark.parametrize("endpoint", ["sampling", "sampling/preview"])
def test_expected_size_requires_a_tag(
    test_client: TestClient, db_session: Session, endpoint: str
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    body = _sampling_request_data(
        n_samples_to_select=1, sampling_result_tag_name="copy", preselected_tag_id=None
    )
    response = test_client.post(
        f"/api/collections/{collection.collection_id}/{endpoint}",
        json={**body, "expected_preselected_count": 0},
    )
    assert response.status_code == 422


@pytest.mark.parametrize("endpoint", ["sampling", "sampling/preview"])
def test_retained_only_requires_expected_size(
    test_client: TestClient, retained_selection: _RetainedSelection, endpoint: str
) -> None:
    response = test_client.post(
        retained_selection.url(endpoint), json=retained_selection.request(additions=0)
    )
    assert response.status_code == 422


@pytest.mark.parametrize("endpoint", ["sampling", "sampling/preview"])
@pytest.mark.parametrize("additions", [0, 1])
def test_sampling_rejects_stale_retained_count(
    test_client: TestClient, retained_selection: _RetainedSelection, endpoint: str, additions: int
) -> None:
    assert len(retained_selection.sample_ids) == 2
    body = {**retained_selection.request(additions=additions), "expected_preselected_count": 1}
    response = test_client.post(retained_selection.url(endpoint), json=body)
    assert response.status_code == 400
    assert "changed" in response.json()["error"]


@pytest.mark.parametrize("additions", [0, 1])
def test_sampling_with_expected_size_requires_new_name(
    test_client: TestClient, retained_selection: _RetainedSelection, additions: int
) -> None:
    body = {
        **retained_selection.request(additions=additions),
        "expected_preselected_count": 2,
        "sampling_result_tag_name": "kept",
        "require_new_tag": False,
    }
    response = test_client.post(retained_selection.url("sampling"), json=body)
    assert response.status_code == 400
    assert "new name" in response.json()["error"]


@pytest.mark.parametrize("endpoint", ["sampling", "sampling/preview"])
def test_retained_only_requires_all_members_in_scope(
    test_client: TestClient, retained_selection: _RetainedSelection, endpoint: str
) -> None:
    scope = {
        "filter_type": "image",
        "sample_filter": {"sample_ids": [str(retained_selection.sample_ids[0])]},
    }
    body = {
        **retained_selection.request(additions=0),
        "expected_preselected_count": 2,
        "filter": scope,
    }
    response = test_client.post(retained_selection.url(endpoint), json=body)
    assert response.status_code == 400
    assert "current filters" in response.json()["error"]


def test_preview_retained_only_returns_members(
    test_client: TestClient, retained_selection: _RetainedSelection
) -> None:
    body = {**retained_selection.request(additions=0), "expected_preselected_count": 2}
    response = test_client.post(retained_selection.url("sampling/preview"), json=body)
    assert response.status_code == 200
    assert sorted(response.json()) == sorted(str(id_) for id_ in retained_selection.sample_ids)


def test_save_retained_only_copies_members(
    test_client: TestClient, db_session: Session, retained_selection: _RetainedSelection
) -> None:
    body = {
        **retained_selection.request(additions=0),
        "expected_preselected_count": 2,
        "require_new_tag": True,
    }
    response = test_client.post(retained_selection.url("sampling"), json=body)
    assert response.status_code == 200
    assert response.json() == {"n_samples_selected": 2, "n_samples_without_embedding": 0}
    saved = tag_resolver.get_by_name(
        session=db_session, collection_id=retained_selection.collection_id, tag_name="copy"
    )
    assert saved is not None
    for tag_id in (saved.tag_id, retained_selection.tag_id):
        assert set(tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=tag_id)) == set(
            retained_selection.sample_ids
        )


def test_save_retained_only_rejects_existing_output(
    test_client: TestClient, db_session: Session, retained_selection: _RetainedSelection
) -> None:
    helpers_resolvers.create_tag(
        session=db_session, collection_id=retained_selection.collection_id, tag_name="copy"
    )
    body = {**retained_selection.request(additions=0), "expected_preselected_count": 2}
    response = test_client.post(retained_selection.url("sampling"), json=body)
    assert response.status_code == 400


@pytest.mark.parametrize("endpoint", ["sampling", "sampling/preview"])
def test_retained_only_skips_metadata_and_sampling(
    test_client: TestClient,
    retained_selection: _RetainedSelection,
    endpoint: str,
    mocker: MockerFixture,
) -> None:
    compute = mocker.spy(sampling_metadata, "compute_metadata")
    select = mocker.spy(sampling_via_db, "select_sample_ids")
    body = {**retained_selection.request(additions=0), "expected_preselected_count": 2}
    assert test_client.post(retained_selection.url(endpoint), json=body).status_code == 200
    compute.assert_not_called()
    select.assert_not_called()


@pytest.mark.parametrize(("destination", "size"), [("result", 2), ("source", 3)])
def test_sampling_reports_saved_membership_when_source_grows(
    test_client: TestClient, db_session: Session, mocker: MockerFixture, destination: str, size: int
) -> None:
    collection_id, sample_ids = helpers_sampling.create_images_with_embeddings(
        session=db_session,
        embeddings_per_image=[{"test_embedding_model": [float(i)]} for i in range(3)],
    )
    tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="source"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=sample_ids[:1]
    )

    def grow_source(session: Session, **_kwargs: object) -> None:
        tag_resolver.add_sample_ids_to_tag_id(
            session=session, tag_id=tag.tag_id, sample_ids=sample_ids[1:]
        )

    mocker.patch.object(sampling_metadata, "compute_metadata", grow_source)
    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json=_sampling_request_data(
            n_samples_to_select=1,
            sampling_result_tag_name=destination,
            preselected_tag_id=tag.tag_id,
        ),
    )
    assert response.status_code == 200
    assert response.json()["n_samples_selected"] == size
    result = tag_resolver.get_by_name(
        session=db_session, collection_id=collection_id, tag_name=destination
    )
    assert result is not None
    saved = tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=result.tag_id)
    assert len(saved) == size
    assert sample_ids[0] in saved


def test_create_sampling__replacement_tag_after_api_validation(
    test_client: TestClient, db_session: Session, mocker: MockerFixture
) -> None:
    collection_id, _ = helpers_sampling.create_images_with_embeddings(
        session=db_session, embeddings_per_image=[{"test_embedding_model": [0.0]}]
    )
    original = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="batch"
    )
    original_id = original.tag_id

    def replace_tag(session: Session, **_kwargs: object) -> None:
        tag_resolver.rename(session=session, tag_id=original_id, new_name="renamed")
        helpers_resolvers.create_tag(session=session, collection_id=collection_id, tag_name="batch")

    mocker.patch.object(sampling_metadata, "compute_metadata", replace_tag)
    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json=_sampling_request_data(
            n_samples_to_select=1, sampling_result_tag_name="batch", preselected_tag_id=original_id
        ),
    )

    assert response.status_code == 400
    assert "already exists" in response.json()["error"]
    replacement = tag_resolver.get_by_name(
        session=db_session, collection_id=collection_id, tag_name="batch"
    )
    assert replacement is not None
    assert (
        tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=replacement.tag_id) == []
    )


def test_create_combination_sampling__preselected_samples_outside_filter(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=5, embedding_model_names=["test_embedding_model"]
    )
    sample_ids = list(
        image_resolver.get_sample_ids(session=db_session, collection_id=collection_id)
    )
    preselected_tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="preselected"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session,
        tag_id=preselected_tag.tag_id,
        sample_ids=sample_ids[:2],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            **_sampling_request_data(
                n_samples_to_select=1,
                sampling_result_tag_name="new_batch",
                preselected_tag_id=preselected_tag.tag_id,
            ),
            "filter": {
                "filter_type": "image",
                "sample_filter": {"sample_ids": [str(sample_id) for sample_id in sample_ids[2:]]},
            },
        },
    )

    assert response.status_code == 400
    assert (
        response.json()["error"]
        == "All samples in the preselected tag must match the current filters."
    )


def test_create_combination_sampling__insufficient_non_preselected_samples(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=3, embedding_model_names=["test_embedding_model"]
    )
    sample_ids = list(
        image_resolver.get_sample_ids(session=db_session, collection_id=collection_id)
    )
    preselected_tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="preselected"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session,
        tag_id=preselected_tag.tag_id,
        sample_ids=sample_ids[:2],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json=_sampling_request_data(
            n_samples_to_select=2,
            sampling_result_tag_name="new_batch",
            preselected_tag_id=preselected_tag.tag_id,
        ),
    )

    assert response.status_code == 400
    assert (
        "only 1 samples are available after excluding preselected samples"
        in response.json()["error"]
    )


def test_create_combination_sampling__preselected_tag_from_another_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=3, embedding_model_names=["test_embedding_model"]
    )
    other_collection = helpers_resolvers.create_collection(
        session=db_session, collection_name="other"
    )
    preselected_tag = helpers_resolvers.create_tag(
        session=db_session,
        collection_id=other_collection.collection_id,
        tag_name="preselected",
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json=_sampling_request_data(
            n_samples_to_select=1,
            sampling_result_tag_name="new_batch",
            preselected_tag_id=preselected_tag.tag_id,
        ),
    )

    assert response.status_code == 400
    assert response.json()["error"] == "Invalid preselected sample tag."


def test_create_combination_sampling__unknown_preselected_tag(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=3, embedding_model_names=["test_embedding_model"]
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json=_sampling_request_data(
            n_samples_to_select=1,
            sampling_result_tag_name="new_batch",
            preselected_tag_id=uuid4(),
        ),
    )

    assert response.status_code == 400
    assert response.json()["error"] == "Invalid preselected sample tag."


def test_create_sampling__passes_request_to_sampling(
    db_session: Session, mocker: MockerFixture
) -> None:
    """Test selection endpoint passes the request payload to sampling."""
    collection = helpers_resolvers.create_collection(
        session=db_session,
        collection_name="legacy-selection-test",
    )
    spy = mocker.patch.object(
        sampling_via_db,
        "sample_and_tag",
        return_value=SamplingResult(n_samples_without_embedding=0, n_samples_selected=3),
    )
    helpers_resolvers.create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[ImageStub(path=f"{i}.jpg") for i in range(3)],
    )

    sampling_api.create_sampling(
        session=db_session,
        collection=collection,
        request=sampling_api.SamplingRequest(
            n_samples_to_select=3,
            sampling_result_tag_name="selection_tag",
            strategies=[
                EmbeddingDiversityStrategy(
                    strategy_name="diversity",
                    embedding_model_name="test_embedding_model",
                )
            ],
        ),
        write_guard=SampleWriteGuard(session=db_session, write_check=None),
    )

    config = spy.call_args.kwargs["config"]
    assert config.sampling_result_tag_name == "selection_tag"


def test_create_combination_sampling__diversity_success_videos(
    test_client: TestClient, db_session: Session
) -> None:
    """Test successful diversity sampling on a video collection."""
    collection_id = helpers_resolvers.fill_db_with_video_samples_and_embeddings(
        session=db_session, n_samples=10, embedding_model_names=["test_embedding_model"]
    )

    request_data = {
        "n_samples_to_select": 3,
        "sampling_result_tag_name": "test_combination_sampling",
        "strategies": [
            {
                "strategy_name": "diversity",
                "embedding_model_name": "test_embedding_model",
            }
        ],
    }

    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)

    assert response.status_code == 200

    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="test_combination_sampling", collection_id=collection_id
    )
    assert created_tag is not None

    tag_filter = VideoFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = video_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=tag_filter
    )
    assert len(result.samples) == 3


def test_create_combination_sampling__deduplication_success(
    test_client: TestClient, db_session: Session
) -> None:
    """Test successful deduplication sampling on an image collection."""
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=20, embedding_model_names=["test_embedding_model"]
    )

    request_data = {
        "n_samples_to_select": 10,
        "sampling_result_tag_name": "test_deduplication_sampling",
        "strategies": [
            {
                "strategy_name": "deduplication",
                "embedding_model_name": "test_embedding_model",
                "stopping_condition_minimum_distance": 5.0,
            }
        ],
    }

    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)

    assert response.status_code == 200

    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="test_deduplication_sampling", collection_id=collection_id
    )
    assert created_tag is not None

    tag_filter = ImageFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=tag_filter
    )
    # The stopping condition halts selection before reaching the requested 10 samples.
    assert 2 <= len(result.samples) < 10


def test_preview_deduplication_uses_distance(test_client: TestClient, db_session: Session) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=10, embedding_model_names=["test_embedding_model"]
    )
    candidates = list(
        image_resolver.get_sample_ids(session=db_session, collection_id=collection_id)
    )[:4]
    tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="candidates"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag.tag_id, sample_ids=candidates
    )
    for distance, expected_count in [(0, 4), (1000, 1)]:
        response = test_client.post(
            f"/api/collections/{collection_id}/sampling/preview",
            json={
                "n_samples_to_select": 4,
                "filter": {"filter_type": "image", "sample_filter": {"tag_ids": [str(tag.tag_id)]}},
                "strategies": [
                    {
                        "strategy_name": "deduplication",
                        "embedding_model_name": "test_embedding_model",
                        "stopping_condition_minimum_distance": distance,
                    }
                ],
            },
        )
        assert response.status_code == 200
        selected = [UUID(value) for value in response.json()]
        assert len(selected) == expected_count
        assert set(selected).issubset(candidates)


@pytest.mark.parametrize("preview", [True, False])
def test_sampling_typicality_requires_two_embeddings(
    test_client: TestClient, db_session: Session, preview: bool
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=1, embedding_model_names=["test_embedding_model"]
    )
    endpoint = f"/api/collections/{collection_id}/sampling"
    response = test_client.post(
        endpoint + "/preview" if preview else endpoint,
        json={
            "n_samples_to_select": 1,
            "strategies": [{"strategy_name": "weights", "metadata_key": "typicality"}],
            "metadata_computations": [{"kind": "typicality", "metadata_name": "typicality"}],
            **({} if preview else {"sampling_result_tag_name": "outliers"}),
        },
    )
    assert response.status_code == 400
    assert "at least two embeddings" in response.json()["error"]
    assert (
        tag_resolver.get_all_by_collection_id(session=db_session, collection_id=collection_id) == []
    )


@pytest.mark.parametrize("fail_selection", [False, True])
def test_preview_rolls_back_computed_metadata(
    test_client: TestClient, db_session: Session, fail_selection: bool
) -> None:
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=10, embedding_model_names=["test_embedding_model"]
    )
    strategy = (
        {"strategy_name": "similarity", "query_tag_name": "missing"}
        if fail_selection
        else {"strategy_name": "weights", "metadata_key": "preview_typicality"}
    )
    response = test_client.post(
        f"/api/collections/{collection_id}/sampling/preview",
        json={
            "n_samples_to_select": 2,
            "strategies": [strategy],
            "metadata_computations": [
                {"kind": "typicality", "metadata_name": "preview_typicality"}
            ],
        },
    )
    if fail_selection:
        assert response.status_code == 400
        assert "missing" in response.json()["error"]
    else:
        assert response.status_code == 200
        assert len(response.json()) == 2
    sample_ids = image_resolver.get_sample_ids(session=db_session, collection_id=collection_id)
    assert all(
        metadata_resolver.get_value_for_sample(
            session=db_session, sample_id=sample_id, key="preview_typicality"
        )
        is None
        for sample_id in sample_ids
    )
    assert (
        tag_resolver.get_all_by_collection_id(session=db_session, collection_id=collection_id) == []
    )


def test_create_combination_sampling__insufficient_samples(
    test_client: TestClient, db_session: Session
) -> None:
    """Test diversity sampling when requesting more samples than available."""
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=2, embedding_model_names=["test_embedding_model"]
    )

    request_data = {
        "n_samples_to_select": 5,
        "sampling_result_tag_name": "test_sampling",
        "strategies": [
            {
                "strategy_name": "diversity",
                "embedding_model_name": "test_embedding_model",
            }
        ],
    }

    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)

    assert response.status_code == 400
    assert "Cannot select 5 samples" in response.json()["error"]
    assert "only 2 samples are available" in response.json()["error"]


def test_create_combination_sampling__duplicate_tag_name(
    test_client: TestClient, db_session: Session
) -> None:
    """Test diversity sampling when tag name already exists."""
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=5, embedding_model_names=["test_embedding_model"]
    )

    request_data = {
        "n_samples_to_select": 3,
        "sampling_result_tag_name": "duplicate_tag",
        "strategies": [
            {
                "strategy_name": "diversity",
                "embedding_model_name": "test_embedding_model",
            }
        ],
    }

    # First request should succeed
    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)
    assert response.status_code == 200

    # Second request with same tag name should fail
    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)
    assert response.status_code == 400
    assert "already exists" in response.json()["error"]


def test_create_combination_sampling__metadata_weighting_success(
    test_client: TestClient, db_session: Session
) -> None:
    """Test successful diversity sampling."""
    collection = helpers_resolvers.create_collection(
        session=db_session, collection_name="test_collection"
    )
    collection_id = collection.collection_id
    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="test_embedding_model",
    )

    samples_with_embeddings = [
        (ImageStub(path="image1.jpg"), [1.0, 0.0, 0.0]),
        (ImageStub(path="image2.jpg"), [0.0, 1.0, 0.0]),
        (ImageStub(path="image3.jpg"), [0.0, 1.0, 1.0]),
    ]
    helpers_resolvers.create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=samples_with_embeddings,
    )
    compute_typicality.compute_typicality_metadata(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        metadata_name="typicality",
    )

    request_data = {
        "n_samples_to_select": 2,
        "sampling_result_tag_name": "test_combination_sampling",
        "strategies": [
            {"strategy_name": "weights", "metadata_key": "typicality"},
            {
                "strategy_name": "diversity",
                "strength": 0.01,
                "embedding_model_name": "test_embedding_model",
            },
        ],
    }

    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)

    assert response.status_code == 200
    assert response.json() == {"n_samples_without_embedding": 0, "n_samples_selected": 2}

    # Verify tag was created with correct samples
    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="test_combination_sampling", collection_id=collection_id
    )
    assert created_tag is not None

    # Verify correct number of samples were selected
    tag_filter = ImageFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=tag_filter
    )
    assert len(result.samples) == 2
    # 2nd embedding is the most typical, then the 3rd. 1st is farthest from them all.
    # Note that we also use diversity, but its strength is downgraded to 0.01.
    assert result.samples[0].file_name == "image2.jpg"
    assert result.samples[1].file_name == "image3.jpg"


def test_create_combination_sampling__metadata_weighting_success_videos(
    test_client: TestClient, db_session: Session
) -> None:
    """Test successful metadata weighting + diversity sampling on a video collection."""
    collection = helpers_resolvers.create_collection(
        session=db_session,
        collection_name="test_video_collection",
        sample_type=SampleType.VIDEO,
    )
    collection_id = collection.collection_id
    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="test_embedding_model",
    )

    videos_with_embeddings = [
        (video_helpers.VideoStub(path="video1.mp4"), [1.0, 0.0, 0.0]),
        (video_helpers.VideoStub(path="video2.mp4"), [0.0, 1.0, 0.0]),
        (video_helpers.VideoStub(path="video3.mp4"), [0.0, 1.0, 1.0]),
    ]
    for video_stub, embedding in videos_with_embeddings:
        video = video_helpers.create_video(
            session=db_session,
            collection_id=collection_id,
            video=video_stub,
        )
        helpers_resolvers.create_sample_embedding(
            session=db_session,
            sample_id=video.sample_id,
            embedding_model_id=embedding_model.embedding_model_id,
            embedding=embedding,
        )
    compute_typicality.compute_typicality_metadata(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        metadata_name="typicality",
    )

    request_data = {
        "n_samples_to_select": 2,
        "sampling_result_tag_name": "test_combination_sampling",
        "strategies": [
            {"strategy_name": "weights", "metadata_key": "typicality"},
            {
                "strategy_name": "diversity",
                "strength": 0.01,
                "embedding_model_name": "test_embedding_model",
            },
        ],
    }

    response = test_client.post(f"/api/collections/{collection_id}/sampling", json=request_data)

    assert response.status_code == 200

    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="test_combination_sampling", collection_id=collection_id
    )
    assert created_tag is not None

    tag_filter = VideoFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = video_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=tag_filter
    )
    assert len(result.samples) == 2
    # Same logic as image test: 2nd and 3rd embeddings are most typical.
    assert result.samples[0].file_name == "video2.mp4"
    assert result.samples[1].file_name == "video3.mp4"


@pytest.mark.parametrize("preview", [True, False], ids=["preview", "direct-save"])
def test_similarity_examples_eligible_in_preview_and_result(
    test_client: TestClient, db_session: Session, preview: bool
) -> None:
    collection_id = helpers_resolvers.create_collection(db_session).collection_id
    reference = [1.0, 0.0]
    model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_dimension=len(reference),
        set_as_default=True,
    )
    images = helpers_resolvers.create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=model.embedding_model_id,
        images_and_embeddings=[
            (ImageStub(path="kept.jpg"), reference),
            (ImageStub(path="example.jpg"), reference),
            (ImageStub(path="near.jpg"), [0.99, 0.1]),
            (ImageStub(path="far.jpg"), [-1.0, 0.0]),
            (ImageStub(path="outside.jpg"), reference),
        ],
    )
    kept, example, near, far, outside = (image.sample_id for image in images)
    examples = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="examples"
    )
    retained = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="kept"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=examples.tag_id, sample_ids=[kept, example, outside]
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=retained.tag_id, sample_ids=[kept]
    )
    eligible = [kept, example, near, far]
    expected_additions = [example, near]
    body = {
        "n_samples_to_select": len(expected_additions),
        "preselected_tag_id": str(retained.tag_id),
        "filter": {
            "filter_type": "image",
            "sample_filter": {"sample_ids": [str(sample_id) for sample_id in eligible]},
        },
        "strategies": [{"strategy_name": "weights", "metadata_key": "similarity-score"}],
        "metadata_computations": [
            {
                "kind": "similarity",
                "metadata_name": "similarity-score",
                "query_tag_id": str(examples.tag_id),
            }
        ],
    }
    url = f"/api/collections/{collection_id}/sampling"
    if preview:
        response = test_client.post(f"{url}/preview", json=body)
        assert response.status_code == 200, response.text
        selected = [UUID(value) for value in response.json()]
    else:
        response = test_client.post(
            url, json={**body, "sampling_result_tag_name": "result", "require_new_tag": True}
        )
        assert response.status_code == 200, response.text
        result = tag_resolver.get_by_name(
            session=db_session, collection_id=collection_id, tag_name="result"
        )
        assert result is not None
        selected = tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=result.tag_id)
    assert sorted(selected) == sorted([kept, *expected_additions])


def test_create_combination_sampling__embedding_similarity_success(
    test_client: TestClient, db_session: Session
) -> None:
    """Similarity sampling creates a tag with the most similar samples."""
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=5, embedding_model_names=["embedding_model_1"]
    )
    all_samples = image_resolver.get_all_by_collection_id(
        session=db_session, pagination=None, collection_id=collection_id
    ).samples
    query_tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="query_tag"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session,
        tag_id=query_tag.tag_id,
        sample_ids=[all_samples[0].sample_id, all_samples[1].sample_id],
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "similarity_sampling",
            "strategies": [
                {
                    "strategy_name": "similarity",
                    "query_tag_name": "query_tag",
                    "embedding_model_name": "embedding_model_1",
                }
            ],
        },
    )

    assert response.status_code == 200

    created_tag = tag_resolver.get_by_name(
        session=db_session,
        tag_name="similarity_sampling",
        collection_id=collection_id,
    )
    assert created_tag is not None

    tag_filter = ImageFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=tag_filter
    )
    actual_sample_paths = {sample.file_path_abs for sample in result.samples}
    assert actual_sample_paths == {"sample_0.jpg", "sample_1.jpg"}


def test_create_combination_sampling__embedding_similarity_missing_query_tag(
    test_client: TestClient, db_session: Session
) -> None:
    """Similarity sampling fails if the query tag does not exist."""
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=5, embedding_model_names=["embedding_model_1"]
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "similarity_sampling",
            "strategies": [
                {
                    "strategy_name": "similarity",
                    "query_tag_name": "missing_query_tag",
                    "embedding_model_name": "embedding_model_1",
                }
            ],
        },
    )

    assert response.status_code == 400
    assert response.json()["error"] == "Query tag with name missing_query_tag not found."


def test_create_combination_sampling__embedding_similarity_query_tag_without_embeddings(
    test_client: TestClient, db_session: Session
) -> None:
    """Similarity sampling fails if the query tag has no embeddings."""
    collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
        session=db_session, n_samples=5, embedding_model_names=["embedding_model_1"]
    )
    helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="empty_query_tag"
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "similarity_sampling",
            "strategies": [
                {
                    "strategy_name": "similarity",
                    "query_tag_name": "empty_query_tag",
                    "embedding_model_name": "embedding_model_1",
                }
            ],
        },
    )

    assert response.status_code == 400
    assert response.json()["error"] == (
        "Query tag empty_query_tag does not have embeddings for embedding model embedding_model_1."
    )


def test_create_combination_sampling__annotation_class_balancing_success(
    test_client: TestClient, db_session: Session
) -> None:
    """Class balancing sampling returns an even class distribution."""
    collection = helpers_resolvers.create_collection(
        session=db_session, collection_name="annotation_balancing_collection"
    )
    class_a = helpers_resolvers.create_annotation_label(
        session=db_session,
        root_collection_id=collection.collection_id,
        label_name="class_a",
    )
    class_b = helpers_resolvers.create_annotation_label(
        session=db_session,
        root_collection_id=collection.collection_id,
        label_name="class_b",
    )
    images = helpers_resolvers.create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[
            ImageStub(path="sample_a_1.jpg"),
            ImageStub(path="sample_a_2.jpg"),
            ImageStub(path="sample_b_1.jpg"),
            ImageStub(path="sample_b_2.jpg"),
        ],
    )
    helpers_resolvers.create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            helpers_resolvers.AnnotationDetails(
                sample_id=images[0].sample_id,
                annotation_label_id=class_a.annotation_label_id,
            ),
            helpers_resolvers.AnnotationDetails(
                sample_id=images[1].sample_id,
                annotation_label_id=class_a.annotation_label_id,
            ),
            helpers_resolvers.AnnotationDetails(
                sample_id=images[2].sample_id,
                annotation_label_id=class_b.annotation_label_id,
            ),
            helpers_resolvers.AnnotationDetails(
                sample_id=images[3].sample_id,
                annotation_label_id=class_b.annotation_label_id,
            ),
        ],
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "balanced_sampling",
            "strategies": [
                {
                    "strategy_name": "balance",
                    "target_distribution": "uniform",
                }
            ],
        },
    )

    assert response.status_code == 200

    created_tag = tag_resolver.get_by_name(
        session=db_session,
        tag_name="balanced_sampling",
        collection_id=collection.collection_id,
    )
    assert created_tag is not None

    tag_filter = ImageFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection.collection_id, filters=tag_filter
    )
    assert len(result.samples) == 2
    selected_annotations = annotation_resolver.get_all_by_parent_sample_ids(
        session=db_session,
        parent_sample_ids=[sample.sample_id for sample in result.samples],
    )
    selected_label_names = annotation_label_resolver.names_by_ids(
        session=db_session,
        ids=[annotation.annotation_label_id for annotation in selected_annotations],
    )
    selected_class_frequencies = Counter(
        selected_label_names[str(annotation.annotation_label_id)]
        for annotation in selected_annotations
    )
    assert selected_class_frequencies == {"class_a": 1, "class_b": 1}


def test_create_combination_sampling__metadata_balancing_success(
    test_client: TestClient, db_session: Session
) -> None:
    """Test successful metadata balancing sampling."""
    collection_id = helpers_sampling.fill_db_with_samples_and_metadata(
        session=db_session,
        metadata=["sunny", "sunny", "rainy"],
        metadata_key="weather",
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "balanced_weather",
            "strategies": [
                {
                    "strategy_name": "metadata_balance",
                    "metadata_key": "weather",
                    "target_distribution": "uniform",
                }
            ],
        },
    )

    assert response.status_code == 200

    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="balanced_weather", collection_id=collection_id
    )
    assert created_tag is not None

    tag_filter = ImageFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = image_resolver.get_all_by_collection_id(
        session=db_session, collection_id=collection_id, filters=tag_filter
    )
    assert len(result.samples) == 2
    assert "sample_2.jpg" in [sample.file_name for sample in result.samples]


def test_create_combination_sampling__metadata_balancing_non_categorical_key(
    test_client: TestClient, db_session: Session
) -> None:
    """Test that balancing a non-categorical metadata key is rejected."""
    collection_id = helpers_sampling.fill_db_with_samples_and_metadata(
        session=db_session,
        metadata=[0.1, 0.2, 0.3],
        metadata_key="sharpness",
    )

    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "balanced_sharpness",
            "strategies": [
                {
                    "strategy_name": "metadata_balance",
                    "metadata_key": "sharpness",
                    "target_distribution": "uniform",
                }
            ],
        },
    )

    assert response.status_code == 400
    assert "balancing requires" in response.json()["error"]


def test_create_combination_sampling__image_filter_success(
    test_client: TestClient,
    db_session: Session,
) -> None:
    """Sampling succeeds when request fits within the ImageFilter pool."""
    collection = helpers_resolvers.create_collection(
        session=db_session, collection_name="test_collection"
    )
    collection_id = collection.collection_id
    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="test_embedding_model",
    )
    images = helpers_resolvers.create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=[
            (helpers_resolvers.ImageStub(path="narrow.jpg", width=100), [1.0, 0.0, 0.0]),
            (helpers_resolvers.ImageStub(path="wide1.jpg", width=300), [0.0, 1.0, 0.0]),
            (helpers_resolvers.ImageStub(path="wide2.jpg", width=300), [0.0, 0.0, 1.0]),
        ],
    )
    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "tag1",
            "strategies": [
                {"strategy_name": "diversity", "embedding_model_name": "test_embedding_model"}
            ],
            "filter": {"filter_type": "image", "width": {"min": 200}},
        },
    )

    assert response.status_code == 200
    tag = tag_resolver.get_by_name(session=db_session, collection_id=collection_id, tag_name="tag1")
    assert tag is not None
    ids = tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=tag.tag_id)
    assert set(ids) == {images[1].sample_id, images[2].sample_id}


def test_create_combination_sampling__video_filter_success(
    test_client: TestClient,
    db_session: Session,
) -> None:
    """Sampling succeeds when request fits within the VideoFilter pool."""
    collection = helpers_resolvers.create_collection(
        session=db_session,
        collection_name="test_video_collection",
        sample_type=SampleType.VIDEO,
    )
    collection_id = collection.collection_id
    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="test_embedding_model",
    )
    narrow_video = video_helpers.create_video(
        session=db_session,
        collection_id=collection_id,
        video=video_helpers.VideoStub(path="narrow.mp4", width=100),
    )
    wide_video1 = video_helpers.create_video(
        session=db_session,
        collection_id=collection_id,
        video=video_helpers.VideoStub(path="wide1.mp4", width=300),
    )
    wide_video2 = video_helpers.create_video(
        session=db_session,
        collection_id=collection_id,
        video=video_helpers.VideoStub(path="wide2.mp4", width=300),
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=narrow_video.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=[1.0, 0.0, 0.0],
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=wide_video1.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=[0.0, 1.0, 0.0],
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=wide_video2.sample_id,
        embedding_model_id=embedding_model.embedding_model_id,
        embedding=[0.0, 0.0, 1.0],
    )
    response = test_client.post(
        f"/api/collections/{collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "tag1",
            "strategies": [
                {"strategy_name": "diversity", "embedding_model_name": "test_embedding_model"}
            ],
            "filter": {"filter_type": "video", "width": {"min": 200}},
        },
    )

    assert response.status_code == 200
    tag = tag_resolver.get_by_name(session=db_session, collection_id=collection_id, tag_name="tag1")
    assert tag is not None
    ids = tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=tag.tag_id)
    assert set(ids) == {wide_video1.sample_id, wide_video2.sample_id}


def test_create_combination_sampling__subpart_diversity_success(
    test_client: TestClient, db_session: Session
) -> None:
    """Subpart diversity sampling creates a tag with the expected number of samples."""
    parent_collection = helpers_resolvers.create_collection(
        session=db_session, collection_name="parent_collection"
    )
    label = helpers_resolvers.create_annotation_label(
        session=db_session,
        root_collection_id=parent_collection.collection_id,
        label_name="object",
    )
    parent_images = helpers_resolvers.create_images(
        db_session=db_session,
        collection_id=parent_collection.collection_id,
        images=[
            helpers_resolvers.ImageStub(path="parent_0.jpg"),
            helpers_resolvers.ImageStub(path="parent_1.jpg"),
            helpers_resolvers.ImageStub(path="parent_2.jpg"),
        ],
    )
    annotations = helpers_resolvers.create_annotations(
        session=db_session,
        collection_id=parent_collection.collection_id,
        annotations=[
            helpers_resolvers.AnnotationDetails(
                sample_id=parent_images[0].sample_id,
                annotation_label_id=label.annotation_label_id,
            ),
            helpers_resolvers.AnnotationDetails(
                sample_id=parent_images[1].sample_id,
                annotation_label_id=label.annotation_label_id,
            ),
            helpers_resolvers.AnnotationDetails(
                sample_id=parent_images[2].sample_id,
                annotation_label_id=label.annotation_label_id,
            ),
        ],
    )
    annotation_collection_id = annotations[0].annotation_collection_id
    crop_embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=annotation_collection_id,
        embedding_model_name="crop_embedding_model",
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=annotations[0].sample_id,
        embedding_model_id=crop_embedding_model.embedding_model_id,
        embedding=[1.0, 0.0],
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=annotations[1].sample_id,
        embedding_model_id=crop_embedding_model.embedding_model_id,
        embedding=[0.0, 1.0],
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=annotations[2].sample_id,
        embedding_model_id=crop_embedding_model.embedding_model_id,
        embedding=[0.5, 0.5],
    )

    response = test_client.post(
        f"/api/collections/{parent_collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "subpart_diversity_sampling",
            "strategies": [
                {
                    "strategy_name": "subpart_diversity",
                    "annotation_source_id": str(annotation_collection_id),
                    "embedding_model_name": "crop_embedding_model",
                }
            ],
        },
    )

    assert response.status_code == 200

    created_tag = tag_resolver.get_by_name(
        session=db_session,
        tag_name="subpart_diversity_sampling",
        collection_id=parent_collection.collection_id,
    )
    assert created_tag is not None

    tag_filter = ImageFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id]))
    result = image_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=parent_collection.collection_id,
        filters=tag_filter,
    )
    assert len(result.samples) == 2


def test_create_combination_sampling__image_collection_rejects_video_filter(
    test_client: TestClient, db_session: Session
) -> None:
    """Image collections reject video filters."""
    collection = helpers_resolvers.create_collection(
        session=db_session, collection_name="test_collection"
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 1,
            "sampling_result_tag_name": "tag1",
            "strategies": [
                {"strategy_name": "diversity", "embedding_model_name": "test_embedding_model"}
            ],
            "filter": {"filter_type": "video", "width": {"min": 200}},
        },
    )

    assert response.status_code == 400
    assert response.json()["error"] == "Invalid filter type for image collection."


def test_create_combination_sampling__video_collection_rejects_image_filter(
    test_client: TestClient, db_session: Session
) -> None:
    """Video collections reject image filters."""
    collection = helpers_resolvers.create_collection(
        session=db_session,
        collection_name="test_video_collection",
        sample_type=SampleType.VIDEO,
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 1,
            "sampling_result_tag_name": "tag1",
            "strategies": [
                {"strategy_name": "diversity", "embedding_model_name": "test_embedding_model"}
            ],
            "filter": {"filter_type": "image", "width": {"min": 200}},
        },
    )

    assert response.status_code == 400
    assert response.json()["error"] == "Invalid filter type for video collection."


def _sampling_request_data(
    n_samples_to_select: int,
    sampling_result_tag_name: str,
    preselected_tag_id: UUID | None,
) -> dict[str, object]:
    """Create a diversity sampling request with the test embedding model."""
    request_data: dict[str, object] = {
        "n_samples_to_select": n_samples_to_select,
        "sampling_result_tag_name": sampling_result_tag_name,
        "strategies": [
            {
                "strategy_name": "diversity",
                "embedding_model_name": "test_embedding_model",
            }
        ],
    }
    if preselected_tag_id is not None:
        request_data["preselected_tag_id"] = str(preselected_tag_id)
    return request_data


def test_create_combination_sampling__sequence_collection(
    test_client: TestClient, db_session: Session
) -> None:
    """Sampling selects from the MCAP sequences that match the filter."""
    collection = helpers_resolvers.create_collection(
        session=db_session, sample_type=SampleType.SEQUENCE
    )
    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="test_embedding_model",
        embedding_dimension=2,
        set_as_default=True,
    )
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    sequence_ids = []
    for embedding in ([1.0, 0.0], [0.0, 1.0], [1.0, 1.0]):
        sequence_id = mcap_group_sequence_resolver.create(
            session=db_session, collection_id=collection.collection_id, recording_id=recording_id
        )
        helpers_resolvers.create_sample_embedding(
            session=db_session,
            sample_id=sequence_id,
            embedding_model_id=embedding_model.embedding_model_id,
            embedding=embedding,
        )
        sequence_ids.append(sequence_id)

    # The filter leaves out the third sequence, so both other sequences are selected.
    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "sequence_sampling",
            "strategies": [
                {"strategy_name": "diversity", "embedding_model_name": "test_embedding_model"}
            ],
            "filter": {
                "filter_type": "mcap_sequence",
                "sample_filter": {"sample_ids": [str(sequence_ids[0]), str(sequence_ids[1])]},
            },
        },
    )

    assert response.status_code == 200
    assert response.json() == {"n_samples_without_embedding": 0, "n_samples_selected": 2}
    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="sequence_sampling", collection_id=collection.collection_id
    )
    assert created_tag is not None
    selected = mcap_group_sequence_resolver.get_sample_ids(
        session=db_session,
        collection_id=collection.collection_id,
        filters=McapSequenceFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id])),
    )
    assert selected == {sequence_ids[0], sequence_ids[1]}


def test_create_combination_sampling__sequence_collection_similarity(
    test_client: TestClient, db_session: Session
) -> None:
    """Similarity sampling selects the MCAP sequences most similar to a tagged sequence."""
    collection = helpers_resolvers.create_collection(
        session=db_session, sample_type=SampleType.SEQUENCE
    )
    embedding_model = helpers_resolvers.create_embedding_model(
        session=db_session,
        collection_id=collection.collection_id,
        embedding_model_name="test_embedding_model",
        embedding_dimension=2,
        set_as_default=True,
    )
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    sequence_ids = []
    for embedding in ([1.0, 0.0], [0.9, 0.1], [0.0, 1.0]):
        sequence_id = mcap_group_sequence_resolver.create(
            session=db_session, collection_id=collection.collection_id, recording_id=recording_id
        )
        helpers_resolvers.create_sample_embedding(
            session=db_session,
            sample_id=sequence_id,
            embedding_model_id=embedding_model.embedding_model_id,
            embedding=embedding,
        )
        sequence_ids.append(sequence_id)
    query_tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection.collection_id, tag_name="query_tag"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=query_tag.tag_id, sample_ids=[sequence_ids[0]]
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 2,
            "sampling_result_tag_name": "similarity_sampling",
            "strategies": [
                {
                    "strategy_name": "similarity",
                    "query_tag_name": "query_tag",
                    "embedding_model_name": "test_embedding_model",
                }
            ],
        },
    )

    assert response.status_code == 200
    created_tag = tag_resolver.get_by_name(
        session=db_session, tag_name="similarity_sampling", collection_id=collection.collection_id
    )
    assert created_tag is not None
    selected = mcap_group_sequence_resolver.get_sample_ids(
        session=db_session,
        collection_id=collection.collection_id,
        filters=McapSequenceFilter(sample_filter=SampleFilter(tag_ids=[created_tag.tag_id])),
    )
    # The first two sequences point in the direction of the tagged sequence.
    assert selected == {sequence_ids[0], sequence_ids[1]}


def test_create_combination_sampling__sequence_collection_rejects_image_filter(
    test_client: TestClient, db_session: Session
) -> None:
    """Sequence collections reject image filters."""
    collection = helpers_resolvers.create_collection(
        session=db_session, sample_type=SampleType.SEQUENCE
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 1,
            "sampling_result_tag_name": "tag1",
            "strategies": [
                {"strategy_name": "diversity", "embedding_model_name": "test_embedding_model"}
            ],
            "filter": {"filter_type": "image", "width": {"min": 200}},
        },
    )

    assert response.status_code == 400
    assert response.json()["error"] == "Invalid filter type for sequence collection."


def test_create_combination_sampling__unsupported_collection(
    test_client: TestClient, db_session: Session
) -> None:
    """Collections of other sample types do not support sampling."""
    collection = helpers_resolvers.create_collection(
        session=db_session, sample_type=SampleType.GROUP
    )

    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling",
        json={
            "n_samples_to_select": 1,
            "sampling_result_tag_name": "tag1",
            "strategies": [
                {"strategy_name": "diversity", "embedding_model_name": "test_embedding_model"}
            ],
        },
    )

    assert response.status_code == 400
    assert response.json()["error"] == (
        "Sampling is only supported for image, video and sequence collections."
    )


@pytest.mark.parametrize(
    ("n_tagged", "scope", "expected_counts"),
    [
        pytest.param(0, {}, {"available": 3, "outside_filter": 0, "retained": 0}, id="empty-tag"),
        pytest.param(
            2,
            {"filter": {"filter_type": "image"}},
            {"available": 1, "outside_filter": 0, "retained": 2},
            id="unfiltered",
        ),
        pytest.param(
            2,
            {"filter": {"filter_type": "image", "width": {"max": 320}}},
            {"available": 0, "outside_filter": 1, "retained": 2},
            id="partially-matching-tag",
        ),
    ],
)
def test_count_sampling_preselection(
    test_client: TestClient,
    db_session: Session,
    n_tagged: int,
    scope: dict[str, object],
    expected_counts: dict[str, int],
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session)
    images = helpers_resolvers.create_images(
        db_session=db_session,
        collection_id=collection.collection_id,
        images=[
            ImageStub(path="a.jpg", width=640),
            ImageStub(path="b.jpg", width=320),
            ImageStub(path="c.jpg", width=640),
        ],
    )
    tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection.collection_id, tag_name="retained"
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session,
        tag_id=tag.tag_id,
        sample_ids=[image.sample_id for image in images[:n_tagged]],
    )
    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling/preselection/{tag.tag_id}",
        json=scope,
    )
    assert response.status_code == 200
    assert response.json() == expected_counts


def test_count_sampling_preselection__other_collection(
    test_client: TestClient, db_session: Session
) -> None:
    collection = helpers_resolvers.create_collection(session=db_session, collection_name="pool")
    other = helpers_resolvers.create_collection(session=db_session, collection_name="other")
    tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=other.collection_id, tag_name="outside"
    )
    response = test_client.post(
        f"/api/collections/{collection.collection_id}/sampling/preselection/{tag.tag_id}", json={}
    )
    assert response.status_code == 400
    assert response.json()["error"] == "Invalid preselected sample tag."


@pytest.mark.parametrize(
    ("tag_unembedded_image", "expected_counts"),
    [
        pytest.param(False, {"available": 1, "outside_filter": 0, "retained": 0}, id="empty-tag"),
        pytest.param(
            True, {"available": 1, "outside_filter": 1, "retained": 1}, id="unembedded-image-tagged"
        ),
    ],
)
def test_count_sampling_preselection__similarity_search(
    test_client: TestClient,
    db_session: Session,
    tag_unembedded_image: bool,
    expected_counts: dict[str, int],
) -> None:
    collection_id, tag_id, unembedded_id = _create_similarity_search_candidates(
        db_session=db_session
    )
    if tag_unembedded_image:
        tag_resolver.add_sample_ids_to_tag_id(
            session=db_session, tag_id=tag_id, sample_ids=[unembedded_id]
        )
    response = test_client.post(
        f"/api/collections/{collection_id}/sampling/preselection/{tag_id}",
        json={"similarity_search": True},
    )
    assert response.status_code == 200
    assert response.json() == expected_counts


def test_create_combination_sampling__similarity_search_excludes_unembedded_preselection(
    test_client: TestClient, db_session: Session
) -> None:
    collection_id, tag_id, unembedded_id = _create_similarity_search_candidates(
        db_session=db_session
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=tag_id, sample_ids=[unembedded_id]
    )
    request = _sampling_request_data(
        n_samples_to_select=1, sampling_result_tag_name="result", preselected_tag_id=tag_id
    )
    response = test_client.post(
        f"/api/collections/{collection_id}/sampling", json={**request, "similarity_search": True}
    )
    assert response.status_code == 400
    assert (
        response.json()["error"]
        == "All samples in the preselected tag must match the current filters."
    )


def _create_similarity_search_candidates(db_session: Session) -> tuple[UUID, UUID, UUID]:
    collection = helpers_resolvers.create_collection(session=db_session)
    collection_id = collection.collection_id
    model = helpers_resolvers.create_embedding_model(
        session=db_session, collection_id=collection_id, set_as_default=True
    )
    visible, hidden = helpers_resolvers.create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[ImageStub(path="visible.jpg"), ImageStub(path="hidden.jpg")],
    )
    helpers_resolvers.create_sample_embedding(
        session=db_session,
        sample_id=visible.sample_id,
        embedding_model_id=model.embedding_model_id,
        embedding=[1.0, 0.0],
    )
    tag = helpers_resolvers.create_tag(
        session=db_session, collection_id=collection_id, tag_name="previous"
    )
    return collection_id, tag.tag_id, hidden.sample_id
