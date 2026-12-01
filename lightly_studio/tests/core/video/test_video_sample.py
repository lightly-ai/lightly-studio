import pytest
from sqlmodel import Session

from lightly_studio.core.annotation import ClassificationAnnotation, CreateClassification
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import video_resolver
from tests.helpers_resolvers import create_collection
from tests.resolvers.video.helpers import VideoStub, create_video


class TestImageSample:
    def test_video_sample(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
        collection_id = collection.collection_id

        video_table = create_video(
            session=db_session,
            collection_id=collection_id,
            video=VideoStub(path="/path/to/sample1.mp4", width=320, height=240),
        )

        sample = VideoSample(inner=video_table)
        assert sample.file_name == "sample1.mp4"
        assert sample.width == 320
        assert sample.height == 240
        assert sample.collection_id == collection.collection_id
        assert sample.file_path_abs == "/path/to/sample1.mp4"
        assert sample.sample_id == video_table.sample_id


@pytest.mark.usefixtures("patch_collection")
def test_add_annotation_classification() -> None:
    session = db_manager.persistent_session()
    collection = create_collection(session=session, sample_type=SampleType.VIDEO)
    video_table = create_video(
        session=session,
        collection_id=collection.collection_id,
        video=VideoStub(path="/path/to/sample.mp4"),
    )
    video = VideoSample(inner=video_table)

    video.add_annotation(
        CreateClassification(class_name="cat", confidence=0.75),
        annotation_source="model-v1",
    )

    assert len(video.annotations) == 1
    annotation = video.annotations[0]
    assert isinstance(annotation, ClassificationAnnotation)
    assert annotation.class_name == "cat"
    assert annotation.confidence == pytest.approx(0.75)
    assert annotation.annotation_source == "model-v1"


@pytest.mark.usefixtures("patch_collection")
def test_set_field() -> None:
    session = db_manager.persistent_session()
    collection = create_collection(session=session, sample_type=SampleType.VIDEO)
    video_table = create_video(
        session=session,
        collection_id=collection.collection_id,
        video=VideoStub(path="/path/to/sample.mp4", fps=30.0),
    )
    video = VideoSample(inner=video_table)

    video.fps = 25.0

    assert video.fps == 25.0
    session.expire_all()
    video_in_db = video_resolver.get_by_id(session=session, sample_id=video.sample_id)
    assert video_in_db is not None
    assert video_in_db.fps == 25.0
