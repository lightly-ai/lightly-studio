from __future__ import annotations

from uuid import UUID

import pytest
from sqlmodel import Session

from lightly_studio.errors import NotFoundError
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.services import annotations_service
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_delete_annotations(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    annotation_id = create_annotation(
        session=db_session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    ).sample_id
    missing_id = UUID("00000000-0000-0000-0000-000000000001")

    # A missing ID stops the delete before it deletes the known annotation.
    with pytest.raises(NotFoundError, match=r"not found"):
        annotations_service.delete_annotations(
            session=db_session, annotation_ids=[annotation_id, missing_id]
        )
    remaining = annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id])
    annotations_service.delete_annotations(session=db_session, annotation_ids=[annotation_id])
    deleted = annotation_resolver.get_by_ids(session=db_session, annotation_ids=[annotation_id])

    assert len(remaining) == 1
    assert deleted == []
