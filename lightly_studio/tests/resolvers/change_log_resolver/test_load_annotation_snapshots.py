from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, update

from lightly_studio.models.annotation.object_detection import ObjectDetectionAnnotationTable
from lightly_studio.resolvers import change_log_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


def test_load_annotation_snapshots(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 1, "y": 2, "width": 30, "height": 40},
    )
    missing_id = UUID("00000000-0000-0000-0000-000000000001")

    snapshots = change_log_resolver.load_annotation_snapshots(
        session=db_session, annotation_ids=[annotation.sample_id, missing_id]
    )

    assert list(snapshots) == [annotation.sample_id]
    snapshot = snapshots[annotation.sample_id]
    assert snapshot.collection_id == annotation.sample.collection_id
    assert snapshot.parent_sample_id == image.sample_id
    assert (snapshot.x, snapshot.y, snapshot.width, snapshot.height) == (1, 2, 30, 40)


def test_load_annotation_snapshots__reads_rows_updated_without_the_orm(
    db_session: Session,
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    annotation = create_annotation(
        session=db_session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": 1},
    )
    db_session.exec(
        update(ObjectDetectionAnnotationTable)
        .where(col(ObjectDetectionAnnotationTable.sample_id) == annotation.sample_id)
        .values(x=5)
    )

    snapshots = change_log_resolver.load_annotation_snapshots(
        session=db_session, annotation_ids=[annotation.sample_id]
    )

    assert snapshots[annotation.sample_id].x == 5
