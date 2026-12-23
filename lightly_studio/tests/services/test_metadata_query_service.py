from __future__ import annotations

import contextlib
import io
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any
from uuid import UUID

import pyarrow as pa
import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError
from lightly_studio.metadata import metadata_arrow
from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import FieldRef
from lightly_studio.models.sample_query import (
    MetadataQueryBody,
    MetadataRecord,
    SampleQueryRequest,
    SortKey,
)
from lightly_studio.models.sort_direction import SortDirection
from lightly_studio.resolvers import metadata_resolver
from lightly_studio.services import metadata_query_service
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_groups,
    create_image,
    create_images,
)
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


@pytest.fixture
def session_events(db_session: Session, mocker: MockerFixture) -> list[str]:
    """Give `db_session` to `db_manager.session` and log when a session opens and closes."""
    events: list[str] = []

    @contextlib.contextmanager
    def logged_session() -> Iterator[Session]:
        events.append("open")
        yield db_session
        events.append("close")

    mocker.patch.object(db_manager, "session", logged_session)
    return events


def test_stream_metadata(
    db_session: Session, mocker: MockerFixture, session_events: list[str]
) -> None:
    mocker.patch.object(metadata_query_service, "METADATA_READ_BATCH_SIZE", 1)
    collection_id = create_collection(session=db_session).collection_id
    images = create_images(
        db_session=db_session,
        collection_id=collection_id,
        images=[
            ImageStub(path="a.jpg", width=10),
            ImageStub(path="b.jpg", width=20),
            ImageStub(path="c.jpg", width=30),
        ],
    )
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[
            (images[0].sample_id, {"weather": "sunny"}),
            (images[1].sample_id, {"weather": "rainy"}),
            (images[2].sample_id, {"weather": "cloudy"}),
        ],
    )
    narrower_than_25 = {
        "type": "integer_expr",
        "field": {"table": "image", "name": "width"},
        "operator": "<",
        "value": 25,
    }
    query = MetadataQueryBody.model_validate(
        {
            "request": {
                "query_expr": {"match_expr": narrower_than_25},
                "sort": [{"field": {"table": "image", "name": "width"}, "direction": "desc"}],
            },
            "limit": None,
        }
    )
    _log_batches(mocker=mocker, events=session_events)

    stream = metadata_query_service.stream_metadata(collection_id=collection_id, query=query)
    session_events.append("return")
    content = b"".join(stream)

    # The batch size is 1, so each sample is one record batch.
    assert len(pa.ipc.open_stream(content).read_all().to_batches()) == 2
    metadata = metadata_arrow.read_batches(source=io.BytesIO(content))
    assert list(metadata) == [images[1].sample_id, images[0].sample_id]
    assert metadata[images[0].sample_id] == {"weather": "sunny"}
    # One session before the return and one for each batch, each closed before a batch is written.
    assert session_events == [
        "open",
        "close",
        "return",
        "open",
        "close",
        "batch",
        "open",
        "close",
        "batch",
    ]


@pytest.mark.usefixtures("session_events")
def test_stream_metadata__query_order_in_one_batch(
    db_session: Session, mocker: MockerFixture
) -> None:
    mocker.patch.object(metadata_query_service, "METADATA_READ_BATCH_SIZE", 2)
    collection_id = create_collection(session=db_session).collection_id
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b")
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[(image_a.sample_id, {"name": "a"}), (image_b.sample_id, {"name": "b"})],
    )

    stream = metadata_query_service.stream_metadata(
        collection_id=collection_id,
        query=MetadataQueryBody(
            request=SampleQueryRequest(
                sort=[
                    SortKey(
                        field=FieldRef(table="image", name="file_name"),
                        direction=SortDirection.desc,
                    )
                ]
            )
        ),
    )
    content = b"".join(stream)

    assert len(pa.ipc.open_stream(content).read_all().to_batches()) == 1
    metadata = metadata_arrow.read_batches(source=io.BytesIO(content))
    assert list(metadata) == [image_b.sample_id, image_a.sample_id]


@pytest.mark.usefixtures("session_events")
def test_stream_metadata__sample_without_metadata(
    db_session: Session, mocker: MockerFixture
) -> None:
    mocker.patch.object(metadata_query_service, "METADATA_READ_BATCH_SIZE", 1)
    collection_id = create_collection(session=db_session).collection_id
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a")
    create_image(session=db_session, collection_id=collection_id, file_path_abs="/b")
    metadata_resolver.bulk_update_metadata(
        session=db_session, sample_metadata=[(image_a.sample_id, {"weather": "sunny"})]
    )

    stream = metadata_query_service.stream_metadata(
        collection_id=collection_id, query=MetadataQueryBody(request=SampleQueryRequest())
    )

    content = b"".join(stream)

    # The read of the sample without metadata still gives a record batch.
    assert [batch.num_rows for batch in pa.ipc.open_stream(content)] == [1, 0]
    metadata = metadata_arrow.read_batches(source=io.BytesIO(content))
    assert metadata == {image_a.sample_id: {"weather": "sunny"}}


@pytest.mark.usefixtures("session_events")
@pytest.mark.parametrize(("limit", "expected_values"), [(0, []), (1, ["a"])])
def test_stream_metadata__limit(
    db_session: Session, limit: int, expected_values: Sequence[str]
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image_a = create_image(session=db_session, collection_id=collection_id, file_path_abs="/a")
    image_b = create_image(session=db_session, collection_id=collection_id, file_path_abs="/b")
    metadata_resolver.bulk_update_metadata(
        session=db_session,
        sample_metadata=[(image_a.sample_id, {"name": "a"}), (image_b.sample_id, {"name": "b"})],
    )

    stream = metadata_query_service.stream_metadata(
        collection_id=collection_id,
        query=MetadataQueryBody(
            request=SampleQueryRequest(
                sort=[SortKey(field=FieldRef(table="image", name="file_name"))]
            ),
            limit=limit,
        ),
    )

    metadata = metadata_arrow.read_batches(source=io.BytesIO(b"".join(stream)))
    assert [values["name"] for values in metadata.values()] == expected_values


@pytest.mark.usefixtures("patch_collection")
def test_stream_metadata__short_sessions() -> None:
    # Unlike with `session_events`, the sessions close and detach the rows that they read.
    with db_manager.session() as session:
        collection_id = create_collection(session=session).collection_id
        sample_id = create_image(session=session, collection_id=collection_id).sample_id
        metadata_resolver.bulk_update_metadata(
            session=session, sample_metadata=[(sample_id, {"weather": "sunny"})]
        )

    stream = metadata_query_service.stream_metadata(
        collection_id=collection_id, query=MetadataQueryBody(request=SampleQueryRequest())
    )

    metadata = metadata_arrow.read_batches(source=io.BytesIO(b"".join(stream)))
    assert metadata == {sample_id: {"weather": "sunny"}}


@pytest.mark.usefixtures("session_events")
def test_stream_metadata__videos_and_video_frames(db_session: Session) -> None:
    video_collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # The video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=video_collection_id,
        video=VideoStub(path="/a.mp4", duration_s=0.2, fps=10.0),
    )
    frame_0, frame_1 = video.frame_sample_ids
    metadata_by_collection_id: dict[UUID, dict[UUID, dict[str, Any]]] = {
        video_collection_id: {video.video_sample_id: {"weather": "sunny"}},
        video.video_frames_collection_id: {frame_0: {"speed": 1}, frame_1: {"speed": 2}},
    }

    for collection_id, expected_metadata in metadata_by_collection_id.items():
        metadata_resolver.bulk_update_metadata(
            session=db_session, sample_metadata=list(expected_metadata.items())
        )
        stream = metadata_query_service.stream_metadata(
            collection_id=collection_id, query=MetadataQueryBody(request=SampleQueryRequest())
        )

        metadata = metadata_arrow.read_batches(source=io.BytesIO(b"".join(stream)))
        assert list(metadata) == list(expected_metadata)
        assert metadata == expected_metadata


@pytest.mark.usefixtures("session_events")
def test_stream_metadata__groups(db_session: Session) -> None:
    collection_id, group_ids = create_groups(session=db_session, count=1)
    metadata_resolver.bulk_update_metadata(
        session=db_session, sample_metadata=[(group_ids[0], {"weather": "sunny"})]
    )

    stream = metadata_query_service.stream_metadata(
        collection_id=collection_id, query=MetadataQueryBody(request=SampleQueryRequest())
    )

    metadata = metadata_arrow.read_batches(source=io.BytesIO(b"".join(stream)))
    assert metadata == {group_ids[0]: {"weather": "sunny"}}


@pytest.mark.usefixtures("session_events")
def test_stream_metadata__unsupported_sample_type(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id

    with pytest.raises(
        ValueError, match=r"^The sample query does not support samples of type annotation\.$"
    ):
        metadata_query_service.stream_metadata(
            collection_id=collection_id, query=MetadataQueryBody(request=SampleQueryRequest())
        )


@pytest.mark.usefixtures("session_events")
def test_stream_metadata__unknown_collection() -> None:
    collection_id = uuid.uuid4()

    with pytest.raises(NotFoundError, match=rf"^Collection with ID {collection_id} not found\.$"):
        metadata_query_service.stream_metadata(
            collection_id=collection_id, query=MetadataQueryBody(request=SampleQueryRequest())
        )


def _log_batches(mocker: MockerFixture, events: list[str]) -> None:
    write_batches = metadata_arrow.write_batches

    def logged_write_batches(batches: Iterable[Mapping[UUID, MetadataRecord]]) -> Iterator[bytes]:
        def logged_batches() -> Iterator[Mapping[UUID, MetadataRecord]]:
            for batch in batches:
                events.append("batch")
                yield batch

        return write_batches(batches=logged_batches())

    mocker.patch.object(metadata_arrow, "write_batches", logged_write_batches)
