from __future__ import annotations

import contextlib
from collections.abc import Sequence
from uuid import UUID, uuid4

import pytest
from pydantic import JsonValue
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.errors import CollectionMismatchError, TagNotFoundError
from lightly_studio.jobs import compute_jobs
from lightly_studio.models.evaluation_task import EvaluationResult
from lightly_studio.resolvers import metadata_resolver, tag_resolver
from tests.api.routes.api.evaluation import helpers as evaluation_helpers
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_samples_with_embeddings,
    create_tag,
)


@pytest.fixture
def job_session(db_session: Session, mocker: MockerFixture) -> Session:
    """The session that the jobs open. DuckDB has one connection, so it is the test session."""
    mocker.patch.object(db_manager, "session", return_value=contextlib.nullcontext(db_session))
    return db_session


def test_compute_typicality(job_session: Session) -> None:
    collection_id, sample_ids = _create_samples_with_embeddings(
        session=job_session, embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0]]
    )

    result = compute_jobs.compute_typicality(
        job_input={"collection_id": str(collection_id), "metadata_name": "my_typicality"},
        _report_progress=_no_progress,
    )

    assert result is None
    values = _metadata_values(session=job_session, sample_ids=sample_ids, key="my_typicality")
    assert values == pytest.approx([0.3225063, 0.4222289, 0.3853082])


def test_compute_similarity(job_session: Session) -> None:
    collection_id, sample_ids = _create_samples_with_embeddings(
        session=job_session, embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0]]
    )
    query_tag = create_tag(session=job_session, collection_id=collection_id, tag_name="query")
    tag_resolver.add_sample_ids_to_tag_id(
        session=job_session, tag_id=query_tag.tag_id, sample_ids=[sample_ids[0]]
    )

    result = compute_jobs.compute_similarity(
        job_input={
            "collection_id": str(collection_id),
            "query_tag_name": "query",
            "metadata_name": "my_similarity",
        },
        _report_progress=_no_progress,
    )

    assert result == "my_similarity"
    values = _metadata_values(session=job_session, sample_ids=sample_ids, key="my_similarity")
    # The first sample is the query sample, so its similarity is the maximum.
    assert values[0] == 1.0
    assert values[1] == pytest.approx(0.2596374)
    assert values[2] == pytest.approx(0.1917562)


def test_compute_similarity__unknown_tag(job_session: Session) -> None:
    collection_id, _ = _create_samples_with_embeddings(
        session=job_session, embeddings=[[1.0, 0.0, 0.0]]
    )

    with pytest.raises(TagNotFoundError, match=r"^Query tag not found$"):
        compute_jobs.compute_similarity(
            job_input={"collection_id": str(collection_id), "query_tag_name": "unknown"},
            _report_progress=_no_progress,
        )


def test_sampling(job_session: Session) -> None:
    collection_id, sample_ids = _create_samples_with_embeddings(
        session=job_session, embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0]]
    )
    assert len(sample_ids) == 3

    result = compute_jobs.sampling(
        job_input={
            "collection_id": str(collection_id),
            "config": _sampling_config(collection_id=collection_id, n_samples_to_select=2),
            "request": {"offset": 1},
            "limit": None,
        },
        _report_progress=_no_progress,
    )

    assert result is None
    tag = tag_resolver.get_by_name(
        session=job_session, tag_name="selected", collection_id=collection_id
    )
    assert tag is not None
    selected_ids = tag_resolver.get_sample_ids_by_tag_id(session=job_session, tag_id=tag.tag_id)
    # The offset skips the first sample, so the two other samples are selected.
    assert set(selected_ids) == {sample_ids[1], sample_ids[2]}


def test_sampling__checked_sample_ids(job_session: Session) -> None:
    collection_id, sample_ids = _create_samples_with_embeddings(
        session=job_session, embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0]]
    )

    compute_jobs.sampling(
        job_input={
            "collection_id": str(collection_id),
            "config": _sampling_config(collection_id=collection_id, n_samples_to_select=3),
            "request": {},
            "checked_sample_ids": [str(sample_ids[0]), str(sample_ids[1])],
        },
        _report_progress=_no_progress,
    )

    tag = tag_resolver.get_by_name(
        session=job_session, tag_name="selected", collection_id=collection_id
    )
    assert tag is not None
    selected_ids = tag_resolver.get_sample_ids_by_tag_id(session=job_session, tag_id=tag.tag_id)
    # The third sample matches the request, but the user may not tag it.
    assert set(selected_ids) == {sample_ids[0], sample_ids[1]}


def test_sampling__no_checked_sample_ids(job_session: Session) -> None:
    collection_id, _ = _create_samples_with_embeddings(
        session=job_session, embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0]]
    )

    compute_jobs.sampling(
        job_input={
            "collection_id": str(collection_id),
            "config": _sampling_config(collection_id=collection_id, n_samples_to_select=3),
            "request": {},
            "checked_sample_ids": [],
        },
        _report_progress=_no_progress,
    )

    # The request matches all three samples, but the user may tag none of them.
    tag = tag_resolver.get_by_name(
        session=job_session, tag_name="selected", collection_id=collection_id
    )
    assert tag is None


def test_sampling__config_of_other_collection(job_session: Session) -> None:
    collection_id = create_collection(session=job_session).collection_id

    with pytest.raises(CollectionMismatchError, match=r"^The sampling config must have"):
        compute_jobs.sampling(
            job_input={
                "collection_id": str(collection_id),
                "config": _sampling_config(collection_id=uuid4(), n_samples_to_select=1),
                "request": {},
            },
            _report_progress=_no_progress,
        )


def test_evaluate(job_session: Session) -> None:
    collection = evaluation_helpers.create_dataset_with_annotations(
        db_session=job_session, image_widths=(10, 20)
    )

    result = compute_jobs.evaluate(
        job_input={
            "collection_id": str(collection.collection_id),
            "request": {"offset": 1},
            "limit": None,
            "task": {
                "task_type": "object_detection",
                "name": "run",
                "gt_annotation_source": "gt",
                "pred_annotation_source": "pred",
                "config": {},
            },
        },
        _report_progress=_no_progress,
    )

    evaluation_result = EvaluationResult.model_validate(result)
    # The offset skips the first of the two samples. Each sample has one GT and one prediction.
    assert evaluation_result.sample_count == 1
    assert evaluation_result.gt_annotation_count == 1
    assert evaluation_result.pred_annotation_count == 1


def _no_progress(current: int, total: int) -> None:
    pass


def _create_samples_with_embeddings(
    session: Session, embeddings: Sequence[list[float]]
) -> tuple[UUID, list[UUID]]:
    collection_id = create_collection(session=session).collection_id
    embedding_model = create_embedding_model(
        session=session,
        collection_id=collection_id,
        embedding_dimension=len(embeddings[0]),
        set_as_default=True,
    )
    images = create_samples_with_embeddings(
        session=session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=[
            (ImageStub(path=f"sample{index}.jpg"), embedding)
            for index, embedding in enumerate(embeddings)
        ],
    )
    return collection_id, [image.sample_id for image in images]


def _metadata_values(session: Session, sample_ids: Sequence[UUID], key: str) -> list[object]:
    return [
        metadata_resolver.get_value_for_sample(session=session, sample_id=sample_id, key=key)
        for sample_id in sample_ids
    ]


def _sampling_config(collection_id: UUID, n_samples_to_select: int) -> JsonValue:
    return {
        "collection_id": str(collection_id),
        "n_samples_to_select": n_samples_to_select,
        "sampling_result_tag_name": "selected",
        "strategies": [{"strategy_name": "diversity"}],
    }
