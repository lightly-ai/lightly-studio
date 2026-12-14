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
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.annotation.object_detection import ObjectDetectionAnnotationTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import change_log_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)

_ACTION_TYPE = "annotation.update_geometry"
_MISSING_ID = UUID("00000000-0000-0000-0000-000000000001")
_UI_CONTEXT = ActionContext(source=ChangeSource.UI, actor_user_id=None)


class _ListRecorder:
    def __init__(self) -> None:
        self.calls: list[tuple[Session, Change]] = []

    @property
    def is_recording(self) -> bool:
        return True

    def record(self, session: Session, change: Change) -> None:
        self.calls.append((session, change))

    @property
    def changes(self) -> list[Change]:
        return [change for _, change in self.calls]


@pytest.fixture
def list_recorder(mocker: MockerFixture) -> Iterator[_ListRecorder]:
    list_recorder = _ListRecorder()
    mocker.patch.object(recorder._process_recorder, "recorder", list_recorder)
    with _UI_CONTEXT.activate():
        yield list_recorder


def test_record_annotation_changes__update(
    db_session: Session, list_recorder: _ListRecorder
) -> None:
    annotation = _create_box(session=db_session, x=1)
    details = annotation.object_detection_details
    assert details is not None

    with change_log_resolver.record_annotation_changes(
        session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
    ):
        details.x = 5
        db_session.add(details)

    assert len(list_recorder.calls) == 1
    session, change = list_recorder.calls[0]
    assert session is db_session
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


def test_record_annotation_changes__update_and_create(
    db_session: Session, list_recorder: _ListRecorder
) -> None:
    annotation = _create_box(session=db_session, x=1)
    details = annotation.object_detection_details
    assert details is not None

    with change_log_resolver.record_annotation_changes(
        session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
    ) as created:
        details.x = 5
        db_session.add(details)
        created_id = _add_box(session=db_session, next_to=annotation, x=7)
        created.add(annotation_ids=[created_id])

    assert len(list_recorder.changes) == 1
    ops = {entity.entity_id: entity.op for entity in list_recorder.changes[0].entities}
    assert ops == {annotation.sample_id: ChangeOp.UPDATE, created_id: ChangeOp.CREATE}


def test_record_annotation_changes__create(
    db_session: Session, list_recorder: _ListRecorder
) -> None:
    annotation = _create_box(session=db_session, x=1)

    with change_log_resolver.record_annotation_changes(
        session=db_session, action_type="annotation.create"
    ) as created:
        created_id = _add_box(session=db_session, next_to=annotation, x=7)
        created.add(annotation_ids=[created_id])

    assert len(list_recorder.changes) == 1
    [entity] = list_recorder.changes[0].entities
    assert entity.entity_id == created_id
    assert entity.op == ChangeOp.CREATE
    assert entity.before is None
    assert entity.after is not None
    assert entity.after["x"] == 7


def test_record_annotation_changes__delete(
    db_session: Session, list_recorder: _ListRecorder, mocker: MockerFixture
) -> None:
    # DuckDB cannot delete an annotation and its details row in one transaction.
    annotation = _create_box(session=db_session, x=1)
    before = change_log_resolver.get_annotation_snapshots(
        session=db_session, annotation_ids=[annotation.sample_id]
    )
    mocker.patch.object(change_log_resolver, "get_annotation_snapshots", side_effect=[before, {}])

    with change_log_resolver.record_annotation_changes(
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


@pytest.mark.postgres_only
def test_record_annotation_changes__delete_rows(
    db_session: Session, list_recorder: _ListRecorder
) -> None:
    annotation = _create_box(session=db_session, x=1)

    with change_log_resolver.record_annotation_changes(
        session=db_session, action_type="annotation.delete", annotation_ids=[annotation.sample_id]
    ):
        db_session.delete(annotation.object_detection_details)
        db_session.delete(annotation)

    assert len(list_recorder.changes) == 1
    [entity] = list_recorder.changes[0].entities
    assert entity.op == ChangeOp.DELETE
    assert entity.after is None


def test_record_annotation_changes__no_change(
    db_session: Session, list_recorder: _ListRecorder
) -> None:
    annotation = _create_box(session=db_session, x=1)

    with change_log_resolver.record_annotation_changes(
        session=db_session,
        action_type=_ACTION_TYPE,
        annotation_ids=[annotation.sample_id, _MISSING_ID],
    ):
        pass

    assert list_recorder.changes == []


def test_record_annotation_changes__block_raises(
    db_session: Session, list_recorder: _ListRecorder
) -> None:
    annotation = _create_box(session=db_session, x=1)
    details = annotation.object_detection_details
    assert details is not None

    def move_box_and_fail() -> None:
        with change_log_resolver.record_annotation_changes(
            session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
        ):
            details.x = 5
            db_session.add(details)
            raise ValueError("edit failed")

    with pytest.raises(ValueError, match="edit failed"):
        move_box_and_fail()

    assert list_recorder.changes == []


def test_record_annotation_changes__block_commits(
    db_session: Session, list_recorder: _ListRecorder
) -> None:
    annotation = _create_box(session=db_session, x=1)
    details = annotation.object_detection_details
    assert details is not None

    with change_log_resolver.record_annotation_changes(
        session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
    ):
        details.x = 5
        db_session.add(details)
        db_session.commit()

    [entity] = list_recorder.changes[0].entities
    assert entity.before is not None
    assert entity.before["x"] == 1
    assert entity.after is not None
    assert entity.after["x"] == 5


def test_record_annotation_changes__nested_blocks(
    db_session: Session,
    list_recorder: _ListRecorder,  # noqa: ARG001
) -> None:
    def enter_nested_blocks() -> None:
        with (
            change_log_resolver.record_annotation_changes(
                session=db_session, action_type=_ACTION_TYPE
            ),
            change_log_resolver.record_annotation_changes(
                session=db_session, action_type=_ACTION_TYPE
            ),
        ):
            pass

    with pytest.raises(RuntimeError, match="Another block"):
        enter_nested_blocks()


def test_record_annotation_changes__annotations_in_two_collections(
    db_session: Session,
    list_recorder: _ListRecorder,  # noqa: ARG001
) -> None:
    first = _create_box(session=db_session, x=1)
    second = _create_box(session=db_session, x=1)

    def move_both_boxes() -> None:
        with change_log_resolver.record_annotation_changes(
            session=db_session,
            action_type=_ACTION_TYPE,
            annotation_ids=[first.sample_id, second.sample_id],
        ):
            for annotation in (first, second):
                details = annotation.object_detection_details
                assert details is not None
                details.x = 5
                db_session.add(details)

    with pytest.raises(ValueError, match="in one collection, got 2"):
        move_both_boxes()


def test_record_annotation_changes__not_recording(
    db_session: Session, mocker: MockerFixture
) -> None:
    annotation = _create_box(session=db_session, x=1)
    mocker.patch.object(recorder._process_recorder, "recorder", NoRecorder())
    spy_get = mocker.spy(change_log_resolver, "get_annotation_snapshots")

    with (
        _UI_CONTEXT.activate(),
        change_log_resolver.record_annotation_changes(
            session=db_session, action_type=_ACTION_TYPE, annotation_ids=[annotation.sample_id]
        ) as created,
    ):
        created.add(annotation_ids=[_MISSING_ID])

    spy_get.assert_not_called()


def test_record_annotation_changes__raises_without_context(db_session: Session) -> None:
    def enter_block() -> None:
        with change_log_resolver.record_annotation_changes(
            session=db_session, action_type=_ACTION_TYPE
        ):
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


def _add_box(session: Session, next_to: AnnotationBaseTable, x: int) -> UUID:
    """Adds a box in the collection of `next_to` and flushes it, with no commit."""
    sample = SampleTable(collection_id=next_to.sample.collection_id)
    session.add(sample)
    session.flush()
    session.add(
        AnnotationBaseTable(
            sample_id=sample.sample_id,
            annotation_label_id=next_to.annotation_label_id,
            annotation_type=AnnotationType.OBJECT_DETECTION,
            parent_sample_id=next_to.parent_sample_id,
        )
    )
    session.flush()
    session.add(
        ObjectDetectionAnnotationTable(sample_id=sample.sample_id, x=x, y=0, width=10, height=10)
    )
    session.flush()
    return sample.sample_id
