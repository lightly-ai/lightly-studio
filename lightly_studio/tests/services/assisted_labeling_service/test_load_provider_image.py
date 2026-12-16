from __future__ import annotations

import io
import uuid
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image
from sqlmodel import Session

from lightly_studio.errors import MediaFileAccessError, NotFoundError, UnknownImageSizeError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.video import VideoFrameCreate
from lightly_studio.resolvers import collection_resolver, video_frame_resolver
from lightly_studio.services import assisted_labeling_service
from tests.helpers_resolvers import create_collection, create_image
from tests.resolvers.video.helpers import VideoStub, create_video, create_video_file


def test_load_provider_image(db_session: Session, tmp_path: Path) -> None:
    file_path = tmp_path / "img.png"
    file_path.write_bytes(b"image data")
    collection = create_collection(session=db_session)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=str(file_path),
        width=100,
        height=50,
    )

    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    assert provider_image.sample_id == image.sample_id
    assert provider_image.width == 100
    assert provider_image.height == 50
    assert provider_image.file_name == "img.png"
    assert provider_image.read_bytes() == b"image data"


def test_load_provider_image__missing_file(db_session: Session, tmp_path: Path) -> None:
    collection = create_collection(session=db_session)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=str(tmp_path / "missing.png"),
    )
    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    with pytest.raises(MediaFileAccessError, match="could not be read"):
        provider_image.read_bytes()


def test_load_provider_image__unreadable_file(db_session: Session, tmp_path: Path) -> None:
    collection = create_collection(session=db_session)
    image = create_image(
        session=db_session, collection_id=collection.collection_id, file_path_abs=str(tmp_path)
    )
    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    with pytest.raises(MediaFileAccessError, match="could not be read"):
        provider_image.read_bytes()


def test_load_provider_image__http_server_denies_access(
    db_session: Session, forbidden_media_url: str
) -> None:
    collection = create_collection(session=db_session)
    image = create_image(
        session=db_session,
        collection_id=collection.collection_id,
        file_path_abs=forbidden_media_url,
    )
    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection.collection_id, sample_id=image.sample_id
    )

    with pytest.raises(MediaFileAccessError, match="could not be read"):
        provider_image.read_bytes()


def test_load_provider_image__unknown_size(db_session: Session) -> None:
    collection = create_collection(session=db_session)
    image = create_image(session=db_session, collection_id=collection.collection_id, width=0)

    with pytest.raises(UnknownImageSizeError, match="has no known size"):
        assisted_labeling_service.load_provider_image(
            session=db_session, collection_id=collection.collection_id, sample_id=image.sample_id
        )


def test_load_provider_image__unknown_sample(db_session: Session) -> None:
    collection = create_collection(session=db_session)

    with pytest.raises(NotFoundError, match="has no image or video frame"):
        assisted_labeling_service.load_provider_image(
            session=db_session, collection_id=collection.collection_id, sample_id=uuid.uuid4()
        )


def test_load_provider_image__other_collection(db_session: Session) -> None:
    collection = create_collection(session=db_session, collection_name="first")
    other_collection = create_collection(session=db_session, collection_name="second")
    image = create_image(session=db_session, collection_id=other_collection.collection_id)

    with pytest.raises(NotFoundError, match="has no image or video frame"):
        assisted_labeling_service.load_provider_image(
            session=db_session, collection_id=collection.collection_id, sample_id=image.sample_id
        )


def test_load_provider_image__video_frame(db_session: Session, tmp_path: Path) -> None:
    video_path = create_video_file(output_path=tmp_path / "clip.mp4", width=64, height=32)
    collection_id, frame_id = _create_video_frame(
        session=db_session, video_path=video_path, width=64, height=32, rotation_deg=0
    )

    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection_id, sample_id=frame_id
    )

    assert provider_image.sample_id == frame_id
    assert provider_image.width == 64
    assert provider_image.height == 32
    assert provider_image.file_name == "clip_0.jpg"
    frame_image = Image.open(io.BytesIO(provider_image.read_bytes()))
    assert frame_image.format == "JPEG"
    assert frame_image.size == (64, 32)


@pytest.mark.parametrize(
    ("rotation_deg", "expected_size"), [(90, (32, 64)), (180, (64, 32)), (270, (32, 64))]
)
def test_load_provider_image__rotated_video_frame(
    db_session: Session, tmp_path: Path, rotation_deg: int, expected_size: tuple[int, int]
) -> None:
    video_path = create_video_file(output_path=tmp_path / "clip.mp4", width=64, height=32)
    collection_id, frame_id = _create_video_frame(
        session=db_session, video_path=video_path, width=64, height=32, rotation_deg=rotation_deg
    )

    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection_id, sample_id=frame_id
    )

    assert (provider_image.width, provider_image.height) == expected_size
    frame_image = Image.open(io.BytesIO(provider_image.read_bytes()))
    assert frame_image.size == expected_size


def test_load_provider_image__missing_video_file(db_session: Session, tmp_path: Path) -> None:
    collection_id, frame_id = _create_video_frame(
        session=db_session,
        video_path=tmp_path / "missing.mp4",
        width=64,
        height=32,
        rotation_deg=0,
    )
    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection_id, sample_id=frame_id
    )

    with pytest.raises(MediaFileAccessError, match="could not be read"):
        provider_image.read_bytes()


def test_load_provider_image__http_server_denies_video_access(
    db_session: Session, forbidden_media_url: str
) -> None:
    collection_id, frame_id = _create_video_frame(
        session=db_session, video_path=forbidden_media_url, width=64, height=32, rotation_deg=0
    )
    provider_image = assisted_labeling_service.load_provider_image(
        session=db_session, collection_id=collection_id, sample_id=frame_id
    )

    with pytest.raises(MediaFileAccessError, match="could not be read"):
        provider_image.read_bytes()


def test_load_provider_image__unknown_video_size(db_session: Session, tmp_path: Path) -> None:
    collection_id, frame_id = _create_video_frame(
        session=db_session, video_path=tmp_path / "clip.mp4", width=0, height=32, rotation_deg=0
    )

    with pytest.raises(UnknownImageSizeError, match="has no known size"):
        assisted_labeling_service.load_provider_image(
            session=db_session, collection_id=collection_id, sample_id=frame_id
        )


def test_load_provider_image__video_frame_other_collection(
    db_session: Session, tmp_path: Path
) -> None:
    collection = create_collection(session=db_session, collection_name="images")
    _, frame_id = _create_video_frame(
        session=db_session, video_path=tmp_path / "clip.mp4", width=64, height=32, rotation_deg=0
    )

    with pytest.raises(NotFoundError, match="has no image or video frame"):
        assisted_labeling_service.load_provider_image(
            session=db_session, collection_id=collection.collection_id, sample_id=frame_id
        )


def test_load_provider_image__video(db_session: Session, tmp_path: Path) -> None:
    collection = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=db_session,
        collection_id=collection.collection_id,
        video=VideoStub(path=tmp_path / "clip.mp4"),
    )

    with pytest.raises(NotFoundError, match="has no image or video frame"):
        assisted_labeling_service.load_provider_image(
            session=db_session, collection_id=collection.collection_id, sample_id=video.sample_id
        )


def _create_video_frame(
    session: Session, video_path: Path | str, width: int, height: int, rotation_deg: int
) -> tuple[UUID, UUID]:
    """Creates a video with its first frame and returns the frame collection ID and frame ID."""
    collection = create_collection(session=session, sample_type=SampleType.VIDEO)
    video = create_video(
        session=session,
        collection_id=collection.collection_id,
        video=VideoStub(path=video_path, width=width, height=height),
    )
    frames_collection_id = collection_resolver.get_or_create_child_collection(
        session=session, collection_id=collection.collection_id, sample_type=SampleType.VIDEO_FRAME
    )
    frame_ids = video_frame_resolver.create_many(
        session=session,
        collection_id=frames_collection_id,
        samples=[
            VideoFrameCreate(
                frame_number=0,
                frame_timestamp_pts=0,
                frame_timestamp_s=0.0,
                parent_sample_id=video.sample_id,
                rotation_deg=rotation_deg,
            )
        ],
    )
    return frames_collection_id, frame_ids[0]
