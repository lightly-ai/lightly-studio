from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationCreate, AnnotationType
from lightly_studio.models.change_log import ChangeOp
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation_label,
    create_collection,
    create_image,
    get_change_history,
)


def test_create_many__records_create(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    boxes = [
        AnnotationCreate(
            annotation_label_id=label.annotation_label_id,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            parent_sample_id=image.sample_id,
            x=x,
            y=0,
            width=10,
            height=10,
        )
        for x in (5, 50)
    ]

    annotation_ids = annotation_resolver.create_many(
        session=db_session, parent_collection_id=collection.collection_id, annotations=boxes
    )

    [history] = get_change_history(
        session=db_session, owner_sample_id=image.sample_id, action_type="annotation.create"
    )
    assert {record.entity_id for record in history.records} == set(annotation_ids)
    assert {record.op for record in history.records} == {ChangeOp.CREATE}
    assert all(record.before is None for record in history.records)
    assert sorted(record.after["x"] for record in history.records if record.after) == [5, 50]
