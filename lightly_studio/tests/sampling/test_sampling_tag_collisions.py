"""Regression tests for concurrent sampling tag changes."""

from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.resolvers import tag_resolver
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import EmbeddingDiversityStrategy, SamplingConfig
from tests.helpers_resolvers import create_tag
from tests.sampling import helpers_sampling


def test_sampling_via_database__tag_created_during_selection(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection_id, sample_ids = helpers_sampling.create_images_with_embeddings(
        session=db_session, embeddings_per_image=[{}, {}]
    )
    config = SamplingConfig(
        collection_id=collection_id,
        n_samples_to_select=1,
        sampling_result_tag_name="batch",
        strategies=[EmbeddingDiversityStrategy()],
    )

    def select_while_another_editor_creates_tag(**_kwargs: object) -> tuple[list[UUID], int]:
        create_tag(session=db_session, collection_id=collection_id, tag_name="batch")
        return [sample_ids[0]], 0

    mocker.patch.object(
        sampling_via_db, "select_sample_ids", select_while_another_editor_creates_tag
    )
    with pytest.raises(ValueError, match="already in use"):
        sampling_via_db.sampling_via_database(
            session=db_session, config=config, input_sample_ids=sample_ids
        )

    tag = tag_resolver.get_by_name(
        session=db_session, collection_id=collection_id, tag_name="batch"
    )
    assert tag is not None
    assert tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=tag.tag_id) == []


def test_sampling_via_database__reads_members_from_original_tag_after_rename(
    db_session: Session, mocker: MockerFixture
) -> None:
    collection_id, (retained, candidate, unrelated) = (
        helpers_sampling.create_images_with_embeddings(
            session=db_session,
            embeddings_per_image=[{"model": [0.0]}, {"model": [1.0]}, {"model": [2.0]}],
        )
    )
    original = create_tag(session=db_session, collection_id=collection_id, tag_name="batch")
    original_id = original.tag_id
    tag_resolver.add_sample_ids_to_tag_id(
        session=db_session, tag_id=original_id, sample_ids=[retained]
    )

    def rename_before_selection(**_kwargs: object) -> object:
        tag_resolver.rename(session=db_session, tag_id=original_id, new_name="renamed")
        replacement = create_tag(session=db_session, collection_id=collection_id, tag_name="batch")
        tag_resolver.add_sample_ids_to_tag_id(
            session=db_session, tag_id=replacement.tag_id, sample_ids=[unrelated]
        )
        return mocker.DEFAULT

    mocker.patch.object(
        sampling_via_db,
        "select_sample_ids",
        side_effect=rename_before_selection,
        wraps=sampling_via_db.select_sample_ids,
    )
    sampling_via_db.sampling_via_database(
        session=db_session,
        config=SamplingConfig(
            collection_id=collection_id,
            preselected_tag_name="batch",
            sampling_result_tag_name="batch",
            n_samples_to_select=1,
            strategies=[EmbeddingDiversityStrategy(embedding_model_name="model")],
        ),
        input_sample_ids=[retained, candidate],
    )
    assert set(tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=original_id)) == {
        retained,
        candidate,
    }
