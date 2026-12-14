from __future__ import annotations

import contextvars
from collections.abc import Iterator
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.change_log import recorder
from lightly_studio.change_log.action_context import ActionContext, ChangeSource
from lightly_studio.change_log.recorder import Change, ChangeEntityType, ChangeOp, NoRecorder
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.resolvers import annotation_resolver, change_log_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)

_ACTION_TYPE = "annotation.update_geometry"
_UI_CONTEXT = ActionContext(source=ChangeSource.UI, actor_user_id=None)


class _ListRecorder:
    def __init__(self) -> None:
        self.changes: list[Change] = []

    @property
    def is_recording(self) -> bool:
        return True

    def record(self, session: Session, change: Change) -> None:  # noqa: ARG002
        self.changes.append(change)


@pytest.fixture
def list_recorder(mocker: MockerFixture) -> Iterator[_ListRecorder]:
    list_recorder = _ListRecorder()
    mocker.patch.object(recorder._process_recorder, "recorder", list_recorder)
    with _UI_CONTEXT.activate():
        yield list_recorder


def test_track_annotations__update(db_session: Session, list_recorder: _ListRecorder) -> None:
    annotation = _create_box(session=db_session, x=1)
    details = annotation.object_detection_details
    assert details is not None

    with change_log_resolver.track_annotations(
        session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
    ):
        details.x = 5
        db_session.add(details)

    assert len(list_recorder.changes) == 1
    change = list_recorder.changes[0]
    assert change.action_type == _ACTION_TYPE
    assert change.collection_id == annotation.sample.collection_id
    assert len(change.entities) == 1
    entity = change.entities[0]
    assert entity.entity_type == ChangeEntityType.ANNOTATION
    assert entity.entity_id == annotation.sample_id
    assert entity.owner_sample_id == annotation.parent_sample_id
    assert entity.op == ChangeOp.UPDATE
    assert entity.before is not None
    assert entity.before["x"] == 1
    assert entity.after is not None
    assert entity.after["x"] == 5


def test_track_annotations__create(db_session: Session, list_recorder: _ListRecorder) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection.collection_id)

    with change_log_resolver.track_annotations(
        session=db_session, action_type="annotation.create"
    ) as created:
        created_ids = annotation_resolver.create_many(
            session=db_session,
            parent_collection_id=collection.collection_id,
            annotations=[
                AnnotationCreate(
                    parent_sample_id=image.sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.OBJECT_DETECTION,
                    x=7,
                    y=0,
                    width=10,
                    height=10,
                )
            ],
        )
        created.add(annotation_ids=created_ids)

    assert len(list_recorder.changes) == 1
    [entity] = list_recorder.changes[0].entities
    assert entity.entity_id == created_ids[0]
    assert entity.op == ChangeOp.CREATE
    assert entity.before is None
    assert entity.after is not None
    assert entity.after["x"] == 7


def test_track_annotations__delete(
    db_session: Session, list_recorder: _ListRecorder, mocker: MockerFixture
) -> None:
    # DuckDB cannot delete an annotation and its details row in one transaction.
    annotation = _create_box(session=db_session, x=1)
    before = change_log_resolver.load_annotation_snapshots(
        session=db_session, annotation_ids=[annotation.sample_id]
    )
    mocker.patch.object(change_log_resolver, "load_annotation_snapshots", side_effect=[before, {}])

    with change_log_resolver.track_annotations(
        session=db_session, action_type="annotation.delete", annotation_ids=[annotation.sample_id]
    ):
        pass

    assert len(list_recorder.changes) == 1
    [entity] = list_recorder.changes[0].entities
    assert entity.entity_id == annotation.sample_id
    assert entity.op == ChangeOp.DELETE
    assert entity.before is not None
    assert entity.before["x"] == 1
    assert entity.after is None


def test_track_annotations__no_change(db_session: Session, list_recorder: _ListRecorder) -> None:
    annotation = _create_box(session=db_session, x=1)

    with change_log_resolver.track_annotations(
        session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
    ):
        pass

    assert list_recorder.changes == []


def test_track_annotations__block_raises(db_session: Session, list_recorder: _ListRecorder) -> None:
    annotation = _create_box(session=db_session, x=1)
    details = annotation.object_detection_details
    assert details is not None

    def move_box_and_fail() -> None:
        with change_log_resolver.track_annotations(
            session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
        ):
            details.x = 5
            db_session.add(details)
            raise ValueError("edit failed")

    with pytest.raises(ValueError, match="edit failed"):
        move_box_and_fail()

    assert list_recorder.changes == []


def test_track_annotations__not_recording(db_session: Session, mocker: MockerFixture) -> None:
    annotation = _create_box(session=db_session, x=1)
    mocker.patch.object(recorder._process_recorder, "recorder", NoRecorder())
    spy_load = mocker.spy(change_log_resolver, "load_annotation_snapshots")

    with (
        _UI_CONTEXT.activate(),
        change_log_resolver.track_annotations(
            session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
        ) as created,
    ):
        created.add(annotation_ids=[UUID("00000000-0000-0000-0000-000000000001")])

    spy_load.assert_not_called()


def test_track_annotations__raises_without_context(db_session: Session) -> None:
    def enter_block() -> None:
        with change_log_resolver.track_annotations(session=db_session, action_type=_ACTION_TYPE):
            pass

    with pytest.raises(RuntimeError, match="No action context is set"):
        contextvars.Context().run(enter_block)


def _create_box(session: Session, x: int) -> AnnotationBaseTable:
    collection = create_collection(session=session)
    image = create_image(session=session, collection_id=collection.collection_id)
    label = create_annotation_label(session=session, root_collection_id=collection.collection_id)
    return create_annotation(
        session=session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": x},
    )
