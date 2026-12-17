from __future__ import annotations

from sqlmodel import Session

from lightly_studio.resolvers import annotation_label_resolver
from tests.helpers_resolvers import create_annotation_label, create_collection


def test_get_or_create_by_names(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    cat = create_annotation_label(
        session=db_session, root_collection_id=collection.collection_id, label_name="cat"
    )

    labels = annotation_label_resolver.get_or_create_by_names(
        session=db_session, dataset_id=collection.dataset_id, label_names=["dog", "cat", "dog"]
    )

    assert [label.annotation_label_name for label in labels] == ["dog", "cat"]
    assert labels[1].annotation_label_id == cat.annotation_label_id
    dog = annotation_label_resolver.get_by_label_name(
        session=db_session, dataset_id=collection.dataset_id, label_name="dog"
    )
    assert dog is not None
    assert labels[0].annotation_label_id == dog.annotation_label_id
