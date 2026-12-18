from __future__ import annotations

from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_get_ids_by_label_ids(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    cat = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="cat"
    )
    dog = create_annotation_label(
        session=db_session, root_collection_id=collection_id, label_name="dog"
    )
    cat_annotation, _ = (
        create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        for label in (cat, dog)
    )

    assert annotation_resolver.get_ids_by_label_ids(
        session=db_session, annotation_label_ids=[cat.annotation_label_id]
    ) == [cat_annotation.sample_id]


def test_get_ids_by_label_ids__no_labels(db_session: Session) -> None:
    assert (
        annotation_resolver.get_ids_by_label_ids(session=db_session, annotation_label_ids=[]) == []
    )
