"""Tests that a change that the recorder adds after a block lands in the commit of the write.

The test covers create, update and delete together, so it has no source module of its own.
"""

from __future__ import annotations

import contextlib
from collections.abc import Collection, Iterator
from uuid import UUID

from sqlmodel import Session
from typing_extensions import override

from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.change_log.action_type import AnnotationAction
from lightly_studio.change_log.recorder import ChangeRecorder, CreatedAnnotations
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation_label import AnnotationLabelTable
from lightly_studio.services import annotations_service
from lightly_studio.services.annotations_service.create_annotation import AnnotationCreateParams
from lightly_studio.services.annotations_service.update_annotation import AnnotationUpdate
from tests.helpers_resolvers import create_annotation_label, create_collection, create_image


class _RowRecorder(ChangeRecorder):
    """Adds one row after each block, like a recorder that keeps its changes in a table."""

    def __init__(self, dataset_id: UUID) -> None:
        self.dataset_id = dataset_id
        self.row_ids: list[UUID] = []

    @override
    @contextlib.contextmanager
    def track_annotations(
        self,
        session: Session,
        action_type: AnnotationAction,
        annotation_ids: Collection[UUID],
    ) -> Iterator[CreatedAnnotations]:
        yield CreatedAnnotations()
        row = AnnotationLabelTable(
            dataset_id=self.dataset_id, annotation_label_name=f"change {len(self.row_ids)}"
        )
        self.row_ids.append(row.annotation_label_id)
        session.add(row)


def test_writes_commit_the_change_of_the_recorder(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    row_recorder = _RowRecorder(dataset_id=collection.dataset_id)
    context = ActionContext(source=ChangeSource.UI, actor_user_id=None, recorder=row_recorder)

    with context.activate():
        annotation = annotations_service.create_annotation(
            session=db_session,
            annotation=AnnotationCreateParams(
                annotation_label_id=label.annotation_label_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                collection_id=collection.collection_id,
                parent_sample_id=image.sample_id,
                x=1,
                y=1,
                width=2,
                height=2,
            ),
        )
        annotation_id = annotation.sample_id
        annotation_collection_id = annotation.annotation_collection_id
        # Each rollback drops what the write before it did not commit.
        db_session.rollback()
        annotations_service.update_annotations(
            session=db_session,
            annotation_updates=[
                AnnotationUpdate(
                    annotation_id=annotation_id,
                    collection_id=annotation_collection_id,
                    label_name="dog",
                )
            ],
        )
        db_session.rollback()
        annotations_service.delete_annotation(session=db_session, annotation_id=annotation_id)
        db_session.rollback()

    assert len(row_recorder.row_ids) == 3
    assert all(
        db_session.get(AnnotationLabelTable, row_id) is not None for row_id in row_recorder.row_ids
    )
