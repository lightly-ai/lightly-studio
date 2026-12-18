from __future__ import annotations

from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import video_resolver
from tests.helpers_resolvers import (
    create_collection,
    create_embedding_model,
    create_sample_embedding,
)
from tests.resolvers.video.helpers import VideoStub, create_video


def test_get_unembedded_sample_ids(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    other_collection_id = create_collection(
        session=db_session, collection_name="other", sample_type=SampleType.VIDEO
    ).collection_id
    model = create_embedding_model(
        session=db_session, collection_id=collection_id, embedding_dimension=2
    )
    other_model = create_embedding_model(
        session=db_session,
        collection_id=collection_id,
        embedding_model_name="other_model",
        embedding_dimension=2,
    )
    embedded = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/a.mp4")
    )
    embedded_by_other_model = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/c.mp4")
    )
    unembedded = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/b.mp4")
    )
    # The resolver does not return a video of a different collection
    create_video(
        session=db_session, collection_id=other_collection_id, video=VideoStub(path="/d.mp4")
    )
    create_sample_embedding(
        session=db_session,
        sample_id=embedded.sample_id,
        embedding_model_id=model.embedding_model_id,
        embedding=[1.0, 2.0],
    )
    create_sample_embedding(
        session=db_session,
        sample_id=embedded_by_other_model.sample_id,
        embedding_model_id=other_model.embedding_model_id,
        embedding=[1.0, 2.0],
    )

    result = video_resolver.get_unembedded_sample_ids(
        session=db_session,
        collection_id=collection_id,
        embedding_model_id=model.embedding_model_id,
    )

    # The result is in the order of the video paths
    assert result == [unembedded.sample_id, embedded_by_other_model.sample_id]


def test_get_unembedded_sample_ids__no_model(db_session: Session) -> None:
    collection_id = create_collection(
        session=db_session, sample_type=SampleType.VIDEO
    ).collection_id
    video_b = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/b.mp4")
    )
    video_a = create_video(
        session=db_session, collection_id=collection_id, video=VideoStub(path="/a.mp4")
    )

    result = video_resolver.get_unembedded_sample_ids(
        session=db_session, collection_id=collection_id, embedding_model_id=None
    )

    assert result == [video_a.sample_id, video_b.sample_id]
