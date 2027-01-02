from __future__ import annotations

from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver
from lightly_studio.utils import batching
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


def test_get_ids_by_label_ids__in_batches(db_session: Session, mocker: MockerFixture) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    labels = [
        create_annotation_label(
            session=db_session, root_collection_id=collection_id, label_name=label_name
        )
        for label_name in ("cat", "dog")
    ]
    annotations = [
        create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )
        for label in labels
    ]
    # A batch size of 1 puts each label in its own query.
    batched = batching.batched
    mocker.patch.object(
        batching, "batched", side_effect=lambda items: batched(items=items, batch_size=1)
    )
    exec_spy = mocker.spy(db_session, "exec")

    annotation_ids = annotation_resolver.get_ids_by_label_ids(
        session=db_session, annotation_label_ids=[label.annotation_label_id for label in labels]
    )

    assert sorted(annotation_ids) == sorted(annotation.sample_id for annotation in annotations)
    assert exec_spy.call_count == 2


def test_get_ids_by_label_ids__no_labels(db_session: Session) -> None:
    assert (
        annotation_resolver.get_ids_by_label_ids(session=db_session, annotation_label_ids=[]) == []
    )
