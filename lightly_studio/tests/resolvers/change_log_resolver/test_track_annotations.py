from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session, col, select

from lightly_studio.change_log import action_context
from lightly_studio.change_log.action_context import ActionContext
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.change_log import ChangeActionTable, ChangeOp, ChangeSource
from lightly_studio.resolvers import annotation_resolver, change_log_resolver
from lightly_studio.resolvers.change_log_resolver import load_annotation_snapshots
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
    get_change_history,
)


@dataclass
class _Box:
    collection_id: UUID
    image_id: UUID
    label_id: UUID
    annotation: AnnotationBaseTable


def test_track_annotations__records_update(db_session: Session) -> None:
    box = _create_box(session=db_session, x=50)

    with change_log_resolver.track_annotations(
        session=db_session, action_type="test.edit", annotation_ids=[box.annotation.sample_id]
    ):
        _set_x(session=db_session, annotation=box.annotation, x=60)

    [history] = get_change_history(
        session=db_session, owner_sample_id=box.image_id, action_type="test.edit"
    )
    assert history.action.action_type == "test.edit"
    assert history.action.collection_id == box.annotation.annotation_collection_id
    [record] = history.records
    assert record.op == ChangeOp.UPDATE
    assert record.entity_id == box.annotation.sample_id
    assert record.before is not None
    assert record.after is not None
    assert record.before["x"] == 50
    assert record.after["x"] == 60


def test_track_annotations__records_create(db_session: Session) -> None:
    box = _create_box(session=db_session, x=50)

    with change_log_resolver.track_annotations(
        session=db_session, action_type="test.create"
    ) as tracker:
        created = create_annotation(
            session=db_session,
            collection_id=box.collection_id,
            sample_id=box.image_id,
            annotation_label_id=box.label_id,
            annotation_data={"x": 70},
        )
        tracker.add_created(entity_ids=[created.sample_id])

    [history] = get_change_history(
        session=db_session, owner_sample_id=box.image_id, action_type="test.create"
    )
    [record] = history.records
    assert record.op == ChangeOp.CREATE
    assert record.before is None
    assert record.after is not None
    assert record.after["x"] == 70


def test_track_annotations__records_delete(db_session: Session) -> None:
    box = _create_box(session=db_session, x=50)

    with change_log_resolver.track_annotations(
        session=db_session, action_type="test.delete", annotation_ids=[box.annotation.sample_id]
    ):
        annotation_resolver.delete_annotations_by_ids(
            session=db_session, annotation_ids=[box.annotation.sample_id]
        )

    [history] = get_change_history(
        session=db_session, owner_sample_id=box.image_id, action_type="test.delete"
    )
    [record] = history.records
    assert record.op == ChangeOp.DELETE
    assert record.before is not None
    assert record.before["x"] == 50
    assert record.after is None


def test_track_annotations__no_change_writes_nothing(db_session: Session) -> None:
    box = _create_box(session=db_session, x=50)

    with change_log_resolver.track_annotations(
        session=db_session, action_type="test.edit", annotation_ids=[box.annotation.sample_id]
    ):
        _set_x(session=db_session, annotation=box.annotation, x=50)

    assert _count_actions(session=db_session) == 0


def test_track_annotations__body_raises_writes_nothing(db_session: Session) -> None:
    box = _create_box(session=db_session, x=50)
    annotation_id = box.annotation.sample_id

    with pytest.raises(ValueError, match="test error"):
        _edit_then_fail(session=db_session, annotation=box.annotation)

    assert _count_actions(session=db_session) == 0
    annotation = annotation_resolver.get_by_id(session=db_session, annotation_id=annotation_id)
    assert annotation is not None
    assert annotation.object_detection_details is not None
    assert annotation.object_detection_details.x == 50


def test_track_annotations__nested_writes_one_action(db_session: Session) -> None:
    box_a = _create_box(session=db_session, x=50)
    box_b = _create_box(session=db_session, x=10)

    with change_log_resolver.track_annotations(
        session=db_session, action_type="test.outer", annotation_ids=[box_a.annotation.sample_id]
    ):
        _set_x(session=db_session, annotation=box_a.annotation, x=60)
        with change_log_resolver.track_annotations(
            session=db_session,
            action_type="test.inner",
            annotation_ids=[box_b.annotation.sample_id],
        ):
            _set_x(session=db_session, annotation=box_b.annotation, x=20)

    assert _test_action_types(session=db_session) == ["test.outer"]
    [history_b] = get_change_history(
        session=db_session, owner_sample_id=box_b.image_id, action_type="test.outer"
    )
    assert history_b.records[0].after is not None
    assert history_b.records[0].after["x"] == 20


def test_track_annotations__commit_false_leaves_transaction_open(db_session: Session) -> None:
    box = _create_box(session=db_session, x=50)

    with change_log_resolver.track_annotations(
        session=db_session,
        action_type="test.edit",
        annotation_ids=[box.annotation.sample_id],
        commit=False,
    ):
        _set_x(session=db_session, annotation=box.annotation, x=60)
    db_session.rollback()

    assert _count_actions(session=db_session) == 0


def test_track_annotations__uses_action_context(db_session: Session) -> None:
    box = _create_box(session=db_session, x=50)
    context = ActionContext(
        source=ChangeSource.UI, actor_email="ana@example.com", actor_role="labeler"
    )

    with (
        action_context.use_action_context(context=context),
        change_log_resolver.track_annotations(
            session=db_session,
            action_type="test.edit",
            annotation_ids=[box.annotation.sample_id],
        ),
    ):
        _set_x(session=db_session, annotation=box.annotation, x=60)

    action = db_session.exec(
        select(ChangeActionTable).where(ChangeActionTable.action_type == "test.edit")
    ).one()
    assert action.source == ChangeSource.UI
    assert action.actor_email == "ana@example.com"
    assert action.actor_role == "labeler"
    assert action.dataset_id is not None


def test_load_annotation_snapshots__batches(db_session: Session, mocker: MockerFixture) -> None:
    boxes = [_create_box(session=db_session, x=x) for x in (1, 2, 3)]
    mocker.patch.object(load_annotation_snapshots, "_BATCH_SIZE", 2)

    snapshots = load_annotation_snapshots.load_annotation_snapshots(
        session=db_session, annotation_ids=[box.annotation.sample_id for box in boxes]
    )

    assert sorted(snapshot.x or 0 for snapshot in snapshots.values()) == [1, 2, 3]


def _create_box(session: Session, x: int) -> _Box:
    collection = create_collection(session=session)
    image = create_image(session=session, collection_id=collection.collection_id)
    label = create_annotation_label(session=session, root_collection_id=collection.collection_id)
    annotation = create_annotation(
        session=session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_data={"x": x},
    )
    return _Box(
        collection_id=collection.collection_id,
        image_id=image.sample_id,
        label_id=label.annotation_label_id,
        annotation=annotation,
    )


def _set_x(session: Session, annotation: AnnotationBaseTable, x: int) -> None:
    details = annotation.object_detection_details
    assert details is not None
    details.x = x
    session.add(details)
    session.flush()


def _edit_then_fail(session: Session, annotation: AnnotationBaseTable) -> None:
    with change_log_resolver.track_annotations(
        session=session, action_type="test.edit", annotation_ids=[annotation.sample_id]
    ):
        _set_x(session=session, annotation=annotation, x=60)
        raise ValueError("test error")


def _count_actions(session: Session) -> int:
    return len(_test_action_types(session=session))


def _test_action_types(session: Session) -> list[str]:
    """Returns the action types that the tests record, not the fixture actions."""
    return list(
        session.exec(
            select(ChangeActionTable.action_type).where(
                col(ChangeActionTable.action_type).startswith("test.")
            )
        ).all()
    )
