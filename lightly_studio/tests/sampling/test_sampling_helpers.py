"""Tests for the shared sampling database helpers."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.resolvers import tag_resolver
from lightly_studio.sampling import sampling_helpers
from tests.sampling import helpers_sampling


def test_get_sample_ids_with_embeddings(db_session: Session) -> None:
    collection_id, sample_ids = helpers_sampling.create_images_with_embeddings(
        session=db_session,
        embeddings_per_image=[
            {"a": [0.0], "b": [0.0]},
            {"a": [1.0]},
            {"b": [2.0]},
            {"a": [3.0], "b": [3.0]},
        ],
    )

    embedded_sample_ids = sampling_helpers.get_sample_ids_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        sample_ids=sample_ids,
        embedding_model_names=["a", "b"],
    )

    assert embedded_sample_ids == {sample_ids[0], sample_ids[3]}


def test_get_sample_ids_with_embeddings__no_models(db_session: Session) -> None:
    collection_id, sample_ids = helpers_sampling.create_images_with_embeddings(
        session=db_session,
        embeddings_per_image=[{"a": [0.0]}, {}],
    )

    embedded_sample_ids = sampling_helpers.get_sample_ids_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        sample_ids=sample_ids,
        embedding_model_names=[],
    )

    assert embedded_sample_ids == set(sample_ids)


def test_create_result_tag__removed_preselection_does_not_target_replacement(
    db_session: Session,
) -> None:
    collection_id, sample_ids = helpers_sampling.create_images_with_embeddings(
        session=db_session, embeddings_per_image=[{}]
    )
    replacement = tag_resolver.get_or_create_sample_tag_by_name(
        session=db_session, collection_id=collection_id, tag_name="batch"
    )
    with pytest.raises(ValueError, match="tag was removed"):
        sampling_helpers.create_result_tag(
            session=db_session,
            collection_id=collection_id,
            tag_name=replacement.name,
            existing_tag_id=uuid4(),
            selected_sample_ids=sample_ids,
        )
    assert (
        tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=replacement.tag_id) == []
    )
