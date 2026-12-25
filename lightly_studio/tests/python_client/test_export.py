"""The Python client exports a dataset query with the same output in local and remote mode."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image as PILImage
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio import ImageDataset, VideoDataset
from lightly_studio.analytics import tracking
from lightly_studio.core.annotation import (
    CreateClassification,
    CreatePolygon,
    CreateSegmentationMask,
)
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.core.dataset_query.video_frame_sample_field import VideoFrameSampleField
from lightly_studio.core.dataset_query.video_sample_field import VideoSampleField
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.database import db_manager
from lightly_studio.export.video_dataset_export import VideoDatasetExport
from lightly_studio.export.video_frame_dataset_export import VideoFrameDatasetExport
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import create_annotation, create_annotation_label, create_image
from tests.resolvers.video.helpers import (
    VideoStub,
    create_video,
    create_video_file,
    create_video_with_frames,
)

# The mask covers the full image of 4 x 2 pixels.
_FULL_IMAGE_MASK = CreateSegmentationMask(
    class_name="cat", x=0, y=0, width=4, height=2, segmentation_mask=[0, 8]
)


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_export(connect_transport: Callable[[], None], tmp_path: Path) -> None:
    session = db_manager.persistent_session()
    collection_id = ImageDataset.create(name="my_dataset").collection_id
    images = [
        create_image(
            session=session,
            collection_id=collection_id,
            file_path_abs=path,
            width=width,
            height=100,
        )
        for path, width in [("/c.png", 300), ("/a.png", 200), ("/b.png", 50), ("/d.png", 400)]
    ]
    cat = create_annotation_label(session=session, root_collection_id=collection_id)
    create_annotation(
        session=session,
        collection_id=collection_id,
        sample_id=images[0].sample_id,
        annotation_label_id=cat.annotation_label_id,
        annotation_data={"x": 10, "y": 20, "width": 30, "height": 40},
    )
    connect_transport()

    dataset = ImageDataset.load(name="my_dataset")
    query = dataset.match(ImageSampleField.width > 100).order_by(
        OrderByField(ImageSampleField.file_name)
    )[1:]
    dataset.export(query).to_coco_object_detections(output_json=tmp_path / "coco.json")
    dataset.export(query).to_yolo_object_detections(output_folder=tmp_path / "yolo")

    coco = json.loads((tmp_path / "coco.json").read_text())
    assert [image["file_name"] for image in coco["images"]] == ["/c.png", "/d.png"]
    assert [annotation["bbox"] for annotation in coco["annotations"]] == [[10.0, 20.0, 30.0, 40.0]]
    yolo_labels = tmp_path / "yolo" / "labels"
    assert (yolo_labels / "c.txt").read_text() == "0 0.08333333333333333 0.4 0.1 0.4\n"
    assert (yolo_labels / "d.txt").read_text() == ""


@pytest.mark.usefixtures("both_transports")
def test_export__coco_captions(db_session: Session, tmp_path: Path) -> None:
    dataset, image = _create_image_dataset(session=db_session, folder=tmp_path)
    image.add_caption(text="A cat.")

    dataset.export().to_coco_captions(output_json=tmp_path / "captions.json")

    captions = json.loads((tmp_path / "captions.json").read_text())
    assert [annotation["caption"] for annotation in captions["annotations"]] == ["A cat."]


@pytest.mark.usefixtures("both_transports")
def test_export__coco_instance_segmentation(db_session: Session, tmp_path: Path) -> None:
    dataset, image = _create_image_dataset(session=db_session, folder=tmp_path)
    image.add_annotation(annotation=_FULL_IMAGE_MASK)

    dataset.export().to_coco_instance_segmentation(output_json=tmp_path / "masks.json")

    masks = json.loads((tmp_path / "masks.json").read_text())
    assert [annotation["bbox"] for annotation in masks["annotations"]] == [[0, 0, 4, 2]]


@pytest.mark.usefixtures("both_transports")
def test_export__yolo_instance_segmentation(db_session: Session, tmp_path: Path) -> None:
    dataset, image = _create_image_dataset(session=db_session, folder=tmp_path)
    # The YOLO export contains only polygons.
    image.add_annotation(
        annotation=CreatePolygon(class_name="cat", polygons=[[(0, 0), (4, 0), (4, 2)]])
    )

    dataset.export().to_yolo_instance_segmentation(output_folder=tmp_path / "yolo")

    assert (tmp_path / "yolo" / "labels" / "a.txt").read_text().startswith("0 ")


@pytest.mark.usefixtures("both_transports")
def test_export__pascalvoc_segmentation_mask(db_session: Session, tmp_path: Path) -> None:
    dataset, image = _create_image_dataset(session=db_session, folder=tmp_path)
    image.add_annotation(annotation=_FULL_IMAGE_MASK)

    dataset.export().to_pascalvoc_segmentation_mask(output_folder=tmp_path / "voc")

    voc_mask = PILImage.open(tmp_path / "voc" / "SegmentationClass" / "a.png")
    assert voc_mask.size == (4, 2)


@pytest.mark.usefixtures("both_transports")
def test_export__csv_classifications(db_session: Session, tmp_path: Path) -> None:
    dataset, image = _create_image_dataset(session=db_session, folder=tmp_path)
    image.add_annotation(annotation=CreateClassification(class_name="cat"))

    dataset.export().to_csv_classifications(output_csv=tmp_path / "classes.csv")

    assert "cat" in (tmp_path / "classes.csv").read_text()


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_export__video(connect_transport: Callable[[], None], tmp_path: Path) -> None:
    session = db_manager.persistent_session()
    dataset = VideoDataset.create(name="my_videos")
    cat = create_annotation_label(session=session, root_collection_id=dataset.collection_id)
    for path in ["/a.mp4", "/b.mp4"]:
        video = create_video(
            session=session, collection_id=dataset.collection_id, video=VideoStub(path=path)
        )
        create_annotation(
            session=session,
            collection_id=dataset.collection_id,
            sample_id=video.sample_id,
            annotation_label_id=cat.annotation_label_id,
            annotation_type=AnnotationType.CLASSIFICATION,
        )
    query = dataset.match(VideoSampleField.file_path_abs == "/b.mp4")
    VideoDatasetExport(session=session, samples=query).to_csv_classifications(
        output_csv=tmp_path / "sql.csv"
    )
    connect_transport()

    VideoDataset.load(name="my_videos").export(query=query).to_csv_classifications(
        output_csv=tmp_path / "export.csv"
    )

    csv_rows = (tmp_path / "export.csv").read_text().splitlines()
    assert csv_rows == (tmp_path / "sql.csv").read_text().splitlines()
    assert [row.split(",")[0] for row in csv_rows] == ["file_path_abs", "/b.mp4"]


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_export__video_frames(connect_transport: Callable[[], None], tmp_path: Path) -> None:
    session = db_manager.persistent_session()
    dataset = VideoDataset.create(name="my_videos")
    video = create_video_with_frames(
        session=session,
        collection_id=dataset.collection_id,
        video=VideoStub(path="/a.mp4", width=100, height=100, duration_s=3.0, fps=1.0),
    )
    cat = create_annotation_label(session=session, root_collection_id=dataset.collection_id)
    create_annotation(
        session=session,
        collection_id=video.video_frames_collection_id,
        sample_id=video.frame_sample_ids[2],
        annotation_label_id=cat.annotation_label_id,
        annotation_data={"x": 10, "y": 20, "width": 30, "height": 40},
    )
    query = dataset.frames().match(VideoFrameSampleField.frame_number >= 1)
    VideoFrameDatasetExport(
        session=session, dataset_id=dataset.dataset_id, samples=query
    ).to_coco_object_detections(output_json=tmp_path / "sql.json")
    connect_transport()

    VideoDataset.load(name="my_videos").frames().export(query=query).to_coco_object_detections(
        output_json=tmp_path / "coco.json"
    )

    coco = json.loads((tmp_path / "coco.json").read_text())
    assert coco == json.loads((tmp_path / "sql.json").read_text())
    assert len(coco["images"]) == 2
    assert [annotation["bbox"] for annotation in coco["annotations"]] == [[10.0, 20.0, 30.0, 40.0]]


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_export__video_frame_images(
    mocker: MockerFixture, connect_transport: Callable[[], None], tmp_path: Path
) -> None:
    session = db_manager.persistent_session()
    dataset = VideoDataset.create(name="my_videos")
    for name in ["b.mp4", "a.mp4"]:
        video_path = create_video_file(tmp_path / name, width=8, height=8, num_frames=3, fps=1)
        create_video_with_frames(
            session=session,
            collection_id=dataset.collection_id,
            video=VideoStub(path=str(video_path), width=8, height=8, duration_s=3.0, fps=1.0),
        )
    query = dataset.frames().match(VideoFrameSampleField.frame_number >= 1)
    VideoFrameDatasetExport(
        session=session, dataset_id=dataset.dataset_id, samples=query
    ).to_image_files(output_dir=tmp_path / "sql", extension=".jpg")
    connect_transport()
    track = mocker.patch.object(tracking, "track")
    output_url = (tmp_path / "frames").as_uri()

    paths = (
        VideoDataset.load(name="my_videos")
        .frames()
        .export(query=query)
        .to_image_files(output_dir=output_url, extension=".jpg")
    )

    image_names = ["a-1-mp4.jpg", "a-2-mp4.jpg", "b-1-mp4.jpg", "b-2-mp4.jpg"]
    assert paths == [f"{output_url}/{name}" for name in image_names]
    assert sorted(path.name for path in (tmp_path / "frames").iterdir()) == image_names
    for name in image_names:
        assert (tmp_path / "frames" / name).read_bytes() == (tmp_path / "sql" / name).read_bytes()
    track.assert_called_once_with(
        event="export_triggered",
        properties={
            "source": "sdk",
            "export_format": "video_frame_images",
            "remote": active_transport.is_remote(),
        },
    )


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
def test_export__video_frame_images_extension_not_supported(
    connect_transport: Callable[[], None], tmp_path: Path
) -> None:
    VideoDataset.create(name="my_videos")
    connect_transport()

    frames = VideoDataset.load(name="my_videos").frames()
    with pytest.raises(ValueError, match=r"Unsupported image extension '.gif'"):
        frames.export().to_image_files(output_dir=tmp_path / "frames", extension=".gif")


@pytest.mark.usefixtures("patch_collection")
@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
def test_export__video_frame_images_remote_output_dir(
    connect_transport: Callable[[], None],
) -> None:
    VideoDataset.create(name="my_videos")
    connect_transport()

    frames = VideoDataset.load(name="my_videos").frames()
    with pytest.raises(ValueError, match=r"the output directory must be a local directory"):
        frames.export().to_image_files(output_dir="s3://bucket/frames")


def _create_image_dataset(session: Session, folder: Path) -> tuple[ImageDataset, ImageSample]:
    """Create a dataset with one image of 4 x 2 pixels."""
    dataset = ImageDataset.create(name="my_dataset")
    path = folder / "a.png"
    PILImage.new(mode="RGB", size=(4, 2)).save(path)
    image = create_image(
        session=session,
        collection_id=dataset.collection_id,
        file_path_abs=str(path),
        width=4,
        height=2,
    )
    return dataset, dataset.get_sample(sample_id=image.sample_id)
