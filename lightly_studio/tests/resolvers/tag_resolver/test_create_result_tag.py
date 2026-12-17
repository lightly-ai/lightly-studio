"""Tests for assigning sampling results to their original tags."""

from uuid import uuid4

import pytest
from sqlmodel import Session

from lightly_studio.resolvers import tag_resolver
from tests.sampling import helpers_sampling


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
        tag_resolver.create_result_tag(
            session=db_session,
            collection_id=collection_id,
            tag_name=replacement.name,
            existing_tag_id=uuid4(),
            selected_sample_ids=sample_ids,
        )
    assert (
        tag_resolver.get_sample_ids_by_tag_id(session=db_session, tag_id=replacement.tag_id) == []
    )
