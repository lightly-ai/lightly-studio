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


def test_get_existing_ids(db_session: Session, mocker: MockerFixture) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)
    first_id, second_id = (
        create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        ).sample_id
        for _ in range(2)
    )
    # A batch size of 1 puts each ID in its own query.
    batched = batching.batched
    mocker.patch.object(
        batching, "batched", side_effect=lambda items: batched(items=items, batch_size=1)
    )
    exec_spy = mocker.spy(db_session, "exec")

    # The image is a sample, but not an annotation.
    existing_ids = annotation_resolver.get_existing_ids(
        session=db_session, annotation_ids=[first_id, second_id, image.sample_id]
    )

    assert existing_ids == {first_id, second_id}
    assert exec_spy.call_count == 3
