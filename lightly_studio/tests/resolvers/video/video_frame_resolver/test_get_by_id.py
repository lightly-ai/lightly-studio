import uuid

from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import video_frame_resolver
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


def test_get_by_id(db_session: Session) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    collection_id = collection.collection_id

    video_frames = create_video_with_frames(
        session=db_session,
        collection_id=collection_id,
        video=VideoStub(path="/path/to/video1.mp4", duration_s=2.0, fps=1),
    )

    frame_sample_id = video_frames.frame_sample_ids[0]

    retrieved_frame = video_frame_resolver.get_by_id(
        session=db_session,
        sample_id=frame_sample_id,
    )

    assert retrieved_frame is not None
    assert retrieved_frame.sample_id == frame_sample_id
    assert retrieved_frame.video.duration_s == 2.0
    assert retrieved_frame.video.fps == 1.0
    assert retrieved_frame.video.file_path_abs == "/path/to/video1.mp4"


def test_get_by_id__unknown_id(db_session: Session) -> None:
    assert video_frame_resolver.get_by_id(session=db_session, sample_id=uuid.uuid4()) is None
