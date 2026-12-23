from __future__ import annotations

import contextlib
import io
from collections.abc import Iterable, Iterator, Sequence
from uuid import UUID, uuid4

import numpy as np
import pyarrow as pa
import pytest
from numpy.typing import NDArray
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.embed import embedding_arrow, embedding_storage
from lightly_studio.errors import EmbeddingModelNotFoundError, NotFoundError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.query_expr import FieldRef
from lightly_studio.models.sample_query import EmbeddingQueryBody, SampleQueryRequest, SortKey
from lightly_studio.services import embedding_query_service
from tests.helpers_resolvers import (
    ImageStub,
    create_collection,
    create_embedding_model,
    create_sample_embedding,
    create_samples_with_embeddings,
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


def test_stream_embeddings(
    db_session: Session, mocker: MockerFixture, session_events: list[str]
) -> None:
    mocker.patch.object(embedding_storage, "EMBEDDING_READ_BATCH_SIZE", 1)
    collection_id = create_collection(session=db_session).collection_id
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    images = create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=[
            (ImageStub(path="a.jpg", width=10), [1.0, 0.0]),
            (ImageStub(path="b.jpg", width=20), [0.0, 1.0]),
            (ImageStub(path="c.jpg", width=30), [1.0, 1.0]),
        ],
    )
    narrower_than_25 = {
        "type": "integer_expr",
        "field": {"table": "image", "name": "width"},
        "operator": "<",
        "value": 25,
    }
    query = EmbeddingQueryBody.model_validate(
        {
            "request": {
                "query_expr": {"match_expr": narrower_than_25},
                "sort": [{"field": {"table": "image", "name": "width"}, "direction": "desc"}],
            },
            "limit": None,
            "embedding_model_name": "my_model",
        }
    )
    _log_batches(mocker=mocker, events=session_events)

    stream = embedding_query_service.stream_embeddings(collection_id=collection_id, query=query)
    session_events.append("return")
    content = b"".join(stream)

    # The batch size is 1, so each sample is one record batch.
    assert len(pa.ipc.open_stream(content).read_all().to_batches()) == 2
    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(content))
    assert sample_ids == [images[1].sample_id, images[0].sample_id]
    np.testing.assert_array_equal(embeddings, [[0.0, 1.0], [1.0, 0.0]])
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
@pytest.mark.parametrize(
    ("limit", "expected_indices", "expected_embeddings"), [(0, [], []), (1, [0], [[1.0, 0.0]])]
)
def test_stream_embeddings__limit(
    db_session: Session,
    limit: int,
    expected_indices: Sequence[int],
    expected_embeddings: Sequence[Sequence[float]],
) -> None:
    collection_id = create_collection(session=db_session).collection_id
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    images = create_samples_with_embeddings(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=embedding_model.embedding_model_id,
        images_and_embeddings=[
            (ImageStub(path="a.jpg"), [1.0, 0.0]),
            (ImageStub(path="b.jpg"), [0.0, 1.0]),
        ],
    )

    stream = embedding_query_service.stream_embeddings(
        collection_id=collection_id,
        query=EmbeddingQueryBody(
            request=SampleQueryRequest(
                sort=[SortKey(field=FieldRef(table="image", name="file_name"))]
            ),
            limit=limit,
            embedding_model_name="my_model",
        ),
    )

    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(b"".join(stream)))
    assert sample_ids == [images[index].sample_id for index in expected_indices]
    assert embeddings.tolist() == expected_embeddings


@pytest.mark.usefixtures("patch_collection")
def test_stream_embeddings__short_sessions() -> None:
    # Unlike with `session_events`, the sessions close and detach the rows that they read.
    with db_manager.session() as session:
        collection_id = create_collection(session=session).collection_id
        embedding_model_id = create_embedding_model(
            session=session,
            collection_id=collection_id,
            embedding_model_name="my_model",
            embedding_dimension=2,
        ).embedding_model_id
        images = create_samples_with_embeddings(
            session=session,
            collection_id=collection_id,
            embedding_model_id=embedding_model_id,
            images_and_embeddings=[(ImageStub(path="a.jpg"), [1.0, 0.0])],
        )
        sample_id = images[0].sample_id

    stream = embedding_query_service.stream_embeddings(
        collection_id=collection_id,
        query=EmbeddingQueryBody(request=SampleQueryRequest(), embedding_model_name="my_model"),
    )

    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(b"".join(stream)))
    assert sample_ids == [sample_id]
    np.testing.assert_array_equal(embeddings, [[1.0, 0.0]])


@pytest.mark.usefixtures("session_events")
def test_stream_embeddings__unknown_model(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id

    with pytest.raises(
        EmbeddingModelNotFoundError, match=r"^Embedding model with name `my_model` not found\.$"
    ):
        embedding_query_service.stream_embeddings(
            collection_id=collection_id,
            query=EmbeddingQueryBody(request=SampleQueryRequest(), embedding_model_name="my_model"),
        )


@pytest.mark.usefixtures("session_events")
def test_stream_embeddings__video_frames(db_session: Session) -> None:
    video_collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    # The video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=video_collection_id,
        video=VideoStub(path="/a.mp4", duration_s=0.2, fps=10.0),
    )
    collection_id = video.video_frames_collection_id
    embedding_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="my_model",
        embedding_dimension=2,
    )
    for sample_id, embedding in zip(video.frame_sample_ids, [[1.0, 0.0], [0.0, 1.0]]):
        create_sample_embedding(
            session=db_session,
            sample_id=sample_id,
            embedding_model_id=embedding_model.embedding_model_id,
            embedding=embedding,
        )
    query = EmbeddingQueryBody(
        request=SampleQueryRequest(
            sort=[SortKey(field=FieldRef(table="video_frame", name="frame_number"))], offset=1
        ),
        embedding_model_name="my_model",
    )

    stream = embedding_query_service.stream_embeddings(collection_id=collection_id, query=query)

    sample_ids, embeddings = embedding_arrow.read_batches(source=io.BytesIO(b"".join(stream)))
    assert sample_ids == [video.frame_sample_ids[1]]
    np.testing.assert_array_equal(embeddings, [[0.0, 1.0]])


@pytest.mark.usefixtures("session_events")
def test_stream_embeddings__unsupported_sample_type(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.ANNOTATION
    ).collection_id
    with pytest.raises(
        ValueError, match=r"^The sample query does not support samples of type annotation\.$"
    ):
        embedding_query_service.stream_embeddings(
            collection_id=collection_id, query=EmbeddingQueryBody(request=SampleQueryRequest())
        )


@pytest.mark.usefixtures("session_events")
def test_stream_embeddings__unknown_collection() -> None:
    collection_id = uuid4()

    with pytest.raises(NotFoundError, match=rf"^Collection with ID {collection_id} not found\.$"):
        embedding_query_service.stream_embeddings(
            collection_id=collection_id, query=EmbeddingQueryBody(request=SampleQueryRequest())
        )


def _log_batches(mocker: MockerFixture, events: list[str]) -> None:
    write_batches = embedding_arrow.write_batches

    def logged_write_batches(
        batches: Iterable[tuple[Sequence[UUID], NDArray[np.float32]]], embedding_dimension: int
    ) -> Iterator[bytes]:
        def logged_batches() -> Iterator[tuple[Sequence[UUID], NDArray[np.float32]]]:
            for batch in batches:
                events.append("batch")
                yield batch

        return write_batches(batches=logged_batches(), embedding_dimension=embedding_dimension)

    mocker.patch.object(embedding_arrow, "write_batches", logged_write_batches)
