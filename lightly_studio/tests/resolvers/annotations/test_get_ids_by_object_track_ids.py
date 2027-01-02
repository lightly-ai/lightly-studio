from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.resolvers import annotation_resolver, object_track_resolver
from lightly_studio.utils import batching
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)


@pytest.mark.parametrize(
    ("batch_size", "expected_queries"), [(batching.DEFAULT_BATCH_SIZE, 1), (1, 2)]
)
def test_get_ids_by_object_track_ids(
    db_session: Session, mocker: MockerFixture, batch_size: int, expected_queries: int
) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    track_a, track_b, track_c = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(object_track_number=1, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=2, dataset_id=collection.dataset_id),
            ObjectTrackCreate(object_track_number=3, dataset_id=collection.dataset_id),
        ],
    )
    first_a, second_a, only_b, _only_c, _no_track = create_annotations(
        session=db_session,
        collection_id=collection.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=image.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            )
            for track_id in (track_a, track_a, track_b, track_c, None)
        ],
    )

    batched = batching.batched
    mocker.patch.object(
        batching, "batched", side_effect=lambda items: batched(items=items, batch_size=batch_size)
    )
    exec_spy = mocker.spy(db_session, "exec")

    ids = annotation_resolver.get_ids_by_object_track_ids(
        session=db_session, object_track_ids=[track_a, track_b]
    )

    assert set(ids) == {first_a.sample_id, second_a.sample_id, only_b.sample_id}
    assert len(ids) == 3
    assert exec_spy.call_count == expected_queries


def test_get_ids_by_object_track_ids__no_ids(db_session: Session) -> None:
    ids = annotation_resolver.get_ids_by_object_track_ids(session=db_session, object_track_ids=[])

    assert ids == []
