from __future__ import annotations

import contextlib
from collections.abc import Sequence
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.jobs import compute_jobs
from lightly_studio.resolvers import metadata_resolver
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_samples_with_embeddings,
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
