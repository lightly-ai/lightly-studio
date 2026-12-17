"""Tests for the base annotation model."""

from __future__ import annotations

import sqlalchemy
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationView
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)

OTHER_DETAILS_TABLES = ["cuboid_3d_annotation", "segmentation_annotation", "polygon_annotation"]


class TestAnnotationView:
    def test_from_annotation_table__reads_only_details_of_annotation_type(
        self, db_session: Session, mocker: MockerFixture
    ) -> None:
        collection = create_collection(session=db_session)
        image = create_image(session=db_session, collection_id=collection.collection_id)
        label = create_annotation_label(
            session=db_session, root_collection_id=collection.collection_id
        )
        annotation = create_annotation(
            session=db_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
            annotation_data={"x": 1, "y": 2, "width": 3, "height": 4},
        )
        db_session.expire_all()

        listener = mocker.Mock()
        engine = db_session.get_bind()
        sqlalchemy.event.listen(engine, "before_cursor_execute", listener)
        try:
            view = AnnotationView.from_annotation_table(annotation=annotation)
        finally:
            sqlalchemy.event.remove(engine, "before_cursor_execute", listener)

        statements = [call.args[2] for call in listener.call_args_list]
        assert not [
            statement
            for statement in statements
            for table in OTHER_DETAILS_TABLES
            if f"FROM {table}" in statement
        ]
        assert view.object_detection_details is not None
        assert (
            view.object_detection_details.x,
            view.object_detection_details.y,
            view.object_detection_details.width,
            view.object_detection_details.height,
        ) == (1, 2, 3, 4)
