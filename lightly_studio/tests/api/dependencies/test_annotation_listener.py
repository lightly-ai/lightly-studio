from __future__ import annotations

from collections.abc import Collection
from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.api.dependencies import annotation_listener
from lightly_studio.resolvers import annotation_resolver
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)


class _RecordingListener:
    def __init__(self) -> None:
        self.calls: list[set[UUID]] = []

    def annotations_changed(self, session: Session, sample_ids: Collection[UUID]) -> None:  # noqa: ARG002
        self.calls.append(set(sample_ids))


def test_get_annotation_listener__does_nothing(db_session: Session) -> None:
    annotation_listener.get_annotation_listener().annotations_changed(
        session=db_session, sample_ids=[uuid4()]
    )

    assert not db_session.new
    assert not db_session.dirty
    assert not db_session.deleted


def test_listens() -> None:
    assert not annotation_listener.listens(listener=annotation_listener.get_annotation_listener())
    assert annotation_listener.listens(listener=_RecordingListener())


def test_notify_annotations__default_listener_reads_no_samples(
    db_session: Session, mocker: MockerFixture
) -> None:
    get_parent_sample_ids = mocker.spy(annotation_resolver, "get_parent_sample_ids")

    annotation_listener.notify_annotations(
        listener=annotation_listener.get_annotation_listener(),
        session=db_session,
        annotation_ids=[uuid4()],
    )

    get_parent_sample_ids.assert_not_called()


def test_notify_annotations_with_object_tracks__default_listener_reads_no_samples(
    db_session: Session, mocker: MockerFixture
) -> None:
    get_parent_sample_ids_with_object_tracks = mocker.spy(
        annotation_resolver, "get_parent_sample_ids_with_object_tracks"
    )

    annotation_listener.notify_annotations_with_object_tracks(
        listener=annotation_listener.get_annotation_listener(),
        session=db_session,
        annotation_ids=[uuid4()],
    )

    get_parent_sample_ids_with_object_tracks.assert_not_called()


def test_notify_on_success__default_listener_reads_no_samples(
    db_session: Session, mocker: MockerFixture
) -> None:
    get_parent_sample_ids = mocker.spy(annotation_resolver, "get_parent_sample_ids")

    with annotation_listener.notify_on_success(
        listener=annotation_listener.get_annotation_listener(),
        session=db_session,
        annotation_ids=[uuid4()],
    ):
        pass

    get_parent_sample_ids.assert_not_called()


def test_notify(db_session: Session) -> None:
    listener = _RecordingListener()
    sample_id = uuid4()

    annotation_listener.notify(
        listener=listener, session=db_session, sample_ids=[sample_id, sample_id]
    )

    assert listener.calls == [{sample_id}]


def test_notify__no_samples(db_session: Session) -> None:
    listener = _RecordingListener()

    annotation_listener.notify(listener=listener, session=db_session, sample_ids=[])

    assert listener.calls == []


def test_notify_annotations(db_session: Session) -> None:
    listener = _RecordingListener()
    image_id, annotation_id = _create_box(session=db_session)

    annotation_listener.notify_annotations(
        listener=listener, session=db_session, annotation_ids=[annotation_id, uuid4()]
    )

    assert listener.calls == [{image_id}]


def test_notify_annotations__unknown_annotations(db_session: Session) -> None:
    listener = _RecordingListener()

    annotation_listener.notify_annotations(
        listener=listener, session=db_session, annotation_ids=[uuid4()]
    )

    assert listener.calls == []


def test_notify_annotations_with_object_tracks(db_session: Session) -> None:
    listener = _RecordingListener()
    image_id, annotation_id = _create_box(session=db_session)

    annotation_listener.notify_annotations_with_object_tracks(
        listener=listener, session=db_session, annotation_ids=[annotation_id, uuid4()]
    )

    assert listener.calls == [{image_id}]


def test_notify_on_success(db_session: Session) -> None:
    listener = _RecordingListener()
    image_id, annotation_id = _create_box(session=db_session)

    with annotation_listener.notify_on_success(
        listener=listener, session=db_session, annotation_ids=[annotation_id]
    ):
        # The listener hears nothing before the block ends.
        assert listener.calls == []

    assert listener.calls == [{image_id}]


def test_notify_on_success__error(db_session: Session) -> None:
    listener = _RecordingListener()
    _, annotation_id = _create_box(session=db_session)

    with (
        pytest.raises(ValueError, match="write failed"),
        annotation_listener.notify_on_success(
            listener=listener, session=db_session, annotation_ids=[annotation_id]
        ),
    ):
        raise ValueError("write failed")

    assert listener.calls == []


def test_notify_with_object_tracks_on_success__default_listener_reads_no_samples(
    db_session: Session, mocker: MockerFixture
) -> None:
    get_parent_sample_ids_with_object_tracks = mocker.spy(
        annotation_resolver, "get_parent_sample_ids_with_object_tracks"
    )
    get_parent_sample_ids_by_object_track_ids = mocker.spy(
        annotation_resolver, "get_parent_sample_ids_by_object_track_ids"
    )

    with annotation_listener.notify_with_object_tracks_on_success(
        listener=annotation_listener.get_annotation_listener(),
        session=db_session,
        annotation_ids=[uuid4()],
        object_track_ids=[uuid4()],
    ):
        pass

    get_parent_sample_ids_with_object_tracks.assert_not_called()
    get_parent_sample_ids_by_object_track_ids.assert_not_called()


def test_notify_with_object_tracks_on_success(db_session: Session, mocker: MockerFixture) -> None:
    listener = _RecordingListener()
    sample_before_id, sample_after_id, annotation_id = uuid4(), uuid4(), uuid4()
    track_sample_before_id, track_sample_after_id, track_id = uuid4(), uuid4(), uuid4()
    get_parent_sample_ids_with_object_tracks = mocker.patch.object(
        annotation_resolver,
        "get_parent_sample_ids_with_object_tracks",
        side_effect=[{sample_before_id}, {sample_after_id}],
    )
    get_parent_sample_ids_by_object_track_ids = mocker.patch.object(
        annotation_resolver,
        "get_parent_sample_ids_by_object_track_ids",
        side_effect=[{track_sample_before_id}, {track_sample_after_id}],
    )

    with annotation_listener.notify_with_object_tracks_on_success(
        listener=listener,
        session=db_session,
        annotation_ids=[annotation_id],
        object_track_ids=[track_id],
    ):
        assert listener.calls == []

    assert get_parent_sample_ids_with_object_tracks.call_count == 2
    assert get_parent_sample_ids_by_object_track_ids.call_count == 2
    assert listener.calls == [
        {sample_before_id, sample_after_id, track_sample_before_id, track_sample_after_id}
    ]


def test_notify_with_object_tracks_on_success__error(db_session: Session) -> None:
    listener = _RecordingListener()
    _, annotation_id = _create_box(session=db_session)

    with (
        pytest.raises(ValueError, match="write failed"),
        annotation_listener.notify_with_object_tracks_on_success(
            listener=listener,
            session=db_session,
            annotation_ids=[annotation_id],
            object_track_ids=[],
        ),
    ):
        raise ValueError("write failed")

    assert listener.calls == []


def _create_box(session: Session) -> tuple[UUID, UUID]:
    """Creates an image with one box. Returns the image and box ids."""
    collection_id = create_collection(session=session).collection_id
    image = create_image(session=session, collection_id=collection_id)
    label = create_annotation_label(session=session, root_collection_id=collection_id)
    annotation = create_annotation(
        session=session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )
    return image.sample_id, annotation.sample_id
