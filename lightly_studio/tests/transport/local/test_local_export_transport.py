from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest
from pytest_mock import MockerFixture

from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.database import db_manager
from lightly_studio.errors import NotFoundError, QueryExprError
from lightly_studio.export.video_dataset_export import VideoDatasetExport
from lightly_studio.export.video_frame_dataset_export import VideoFrameDatasetExport
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.collection import SampleType
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample_query import SampleQueryRequest, SortKey
from lightly_studio.resolvers import object_track_resolver
from lightly_studio.services import export_service
from lightly_studio.transport.export_transport import ExportTransport
from lightly_studio.transport.local.local_export_transport import LocalExportTransport
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_caption,
    create_collection,
    create_image,
)
from tests.resolvers.video.helpers import VideoStub, create_video_file, create_video_with_frames


@pytest.mark.usefixtures("patch_collection")
class TestLocalExportTransport:
    def test_export(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        create_image(
            session=session, collection_id=collection_id, file_path_abs="/a.png", width=100
        )
        create_image(
            session=session, collection_id=collection_id, file_path_abs="/b.png", width=200
        )
        query_expr = QueryExpr(
            match_expr=IntegerExpr(
                field=FieldRef(table="image", name="width"),
                operator=OrdinalComparisonOperator.GT,
                value=150,
            )
        )
        output_json = tmp_path / "coco.json"
        transport: ExportTransport = LocalExportTransport()

        transport.export(
            collection_id=collection_id,
            request=SampleQueryRequest(query_expr=query_expr),
            limit=None,
            task=_coco_export_task(output_path=output_json),
        )

        coco = json.loads(output_json.read_text())
        assert [image["file_name"] for image in coco["images"]] == ["/b.png"]

    def test_export__all_samples(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        create_image(session=session, collection_id=collection_id, file_path_abs="/a.png")
        create_image(session=session, collection_id=collection_id, file_path_abs="/b.png")
        output_json = tmp_path / "coco.json"

        LocalExportTransport().export(
            collection_id=collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=_coco_export_task(output_path=output_json),
        )

        coco = json.loads(output_json.read_text())
        assert [image["file_name"] for image in coco["images"]] == ["/a.png", "/b.png"]

    def test_export__captions(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        image = create_image(
            session=session,
            collection_id=collection_id,
            file_path_abs="/a.png",
            width=100,
            height=50,
        )
        create_caption(
            session=session,
            collection_id=collection_id,
            parent_sample_id=image.sample_id,
            text="a cat",
        )
        output_json = tmp_path / "captions.json"

        LocalExportTransport().export(
            collection_id=collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=ExportTask(
                export_format=ExportFormat.CAPTION_COCO,
                output_path=output_json,
                annotation_collection_id=None,
            ),
        )

        assert json.loads(output_json.read_text()) == {
            "images": [{"id": 0, "file_name": "/a.png", "width": 100, "height": 50}],
            "annotations": [{"id": 0, "image_id": 0, "caption": "a cat"}],
        }

    def test_export__sort_and_slice(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        for path, width in [("/a.png", 300), ("/b.png", 100), ("/c.png", 200), ("/d.png", 400)]:
            create_image(
                session=session, collection_id=collection_id, file_path_abs=path, width=width
            )
        output_json = tmp_path / "coco.json"

        LocalExportTransport().export(
            collection_id=collection_id,
            request=SampleQueryRequest(
                sort=[SortKey(field=FieldRef(table="image", name="width"))], offset=1
            ),
            limit=2,
            task=_coco_export_task(output_path=output_json),
        )

        coco = json.loads(output_json.read_text())
        assert [image["file_name"] for image in coco["images"]] == ["/c.png", "/a.png"]

    def test_export__annotation_collection_id(self, mocker: MockerFixture, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        annotation_collection_id = uuid4()
        export_samples = mocker.MagicMock()
        mocker.patch.dict(
            export_service._IMAGE_EXPORTS,
            {ExportFormat.OBJECT_DETECTION_COCO: export_samples},
        )

        LocalExportTransport().export(
            collection_id=collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=ExportTask(
                export_format=ExportFormat.OBJECT_DETECTION_COCO,
                output_path=tmp_path / "coco.json",
                annotation_collection_id=annotation_collection_id,
            ),
        )

        export_samples.assert_called_once_with(
            mocker.ANY, tmp_path / "coco.json", annotation_collection_id
        )

    def test_export__field_of_other_table(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id
        query_expr = QueryExpr(
            match_expr=IntegerExpr(
                field=FieldRef(table="video", name="width"),
                operator=OrdinalComparisonOperator.GT,
                value=150,
            )
        )

        with pytest.raises(QueryExprError, match=r"video.width is not valid here"):
            LocalExportTransport().export(
                collection_id=collection_id,
                request=SampleQueryRequest(query_expr=query_expr),
                limit=None,
                task=_coco_export_task(output_path=tmp_path / "coco.json"),
            )

    def test_export__format_not_for_images(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(session=session).collection_id

        with pytest.raises(ValueError, match=r"'youtube_vis_segmentation' is not supported"):
            LocalExportTransport().export(
                collection_id=collection_id,
                request=SampleQueryRequest(),
                limit=None,
                task=ExportTask(
                    export_format=ExportFormat.YOUTUBE_VIS_SEGMENTATION,
                    output_path=tmp_path / "export.json",
                    annotation_collection_id=None,
                ),
            )

    @pytest.mark.parametrize(
        ("export_format", "export_locally", "exported_annotation_text"),
        [
            (ExportFormat.CLASSIFICATION_CSV, VideoDatasetExport.to_csv_classifications, "cat"),
            (
                ExportFormat.YOUTUBE_VIS_SEGMENTATION,
                VideoDatasetExport.to_youtube_vis_segmentation_mask,
                '"segmentations"',
            ),
        ],
    )
    def test_export__videos(
        self,
        tmp_path: Path,
        export_format: ExportFormat,
        export_locally: Callable[[VideoDatasetExport, Path], None],
        exported_annotation_text: str,
    ) -> None:
        session = db_manager.persistent_session()
        dataset = VideoDataset.create(name="videos")
        collection_id = dataset.collection_id
        video = create_video_with_frames(
            session=session,
            collection_id=collection_id,
            video=VideoStub(width=3, height=2, duration_s=1.0, fps=1.0),
        )
        cat = create_annotation_label(session=session, root_collection_id=collection_id)
        # The YouTube-VIS export includes only annotations with an object track.
        track_id = object_track_resolver.create_many(
            session=session,
            tracks=[ObjectTrackCreate(object_track_number=1, dataset_id=dataset.dataset_id)],
        )[0]
        create_annotation(
            session=session,
            collection_id=collection_id,
            sample_id=video.video_sample_id,
            annotation_label_id=cat.annotation_label_id,
            annotation_type=AnnotationType.CLASSIFICATION,
        )
        create_annotation(
            session=session,
            collection_id=video.video_frames_collection_id,
            sample_id=video.frame_sample_ids[0],
            annotation_label_id=cat.annotation_label_id,
            annotation_type=AnnotationType.SEGMENTATION_MASK,
            annotation_data={"segmentation_mask": [0, 1, 5], "object_track_id": track_id},
        )
        expected_path = tmp_path / "expected"
        export_locally(VideoDatasetExport(session=session, samples=dataset.query()), expected_path)
        assert exported_annotation_text in expected_path.read_text()

        LocalExportTransport().export(
            collection_id=collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=ExportTask(
                export_format=export_format,
                output_path=tmp_path / "export",
                annotation_collection_id=None,
            ),
        )

        assert (tmp_path / "export").read_text() == expected_path.read_text()

    @pytest.mark.parametrize(
        ("export_format", "export_locally"),
        [
            (
                ExportFormat.OBJECT_DETECTION_COCO,
                VideoFrameDatasetExport.to_coco_object_detections,
            ),
            (
                ExportFormat.OBJECT_DETECTION_YOLO,
                VideoFrameDatasetExport.to_yolo_object_detections,
            ),
        ],
    )
    def test_export__video_frames(
        self,
        tmp_path: Path,
        export_format: ExportFormat,
        export_locally: Callable[[VideoFrameDatasetExport, Path], None],
    ) -> None:
        session = db_manager.persistent_session()
        dataset = VideoDataset.create(name="videos")
        # The frames of video "a" come first, because frames sort by the video path.
        video_b = create_video_with_frames(
            session=session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/videos/b.mp4", duration_s=2.0, fps=1.0),
        )
        video_a = create_video_with_frames(
            session=session,
            collection_id=dataset.collection_id,
            video=VideoStub(path="/videos/a.mp4", duration_s=2.0, fps=1.0),
        )
        cat = create_annotation_label(session=session, root_collection_id=dataset.collection_id)
        for frame_id in [video_b.frame_sample_ids[1], video_a.frame_sample_ids[0]]:
            create_annotation(
                session=session,
                collection_id=video_a.video_frames_collection_id,
                sample_id=frame_id,
                annotation_label_id=cat.annotation_label_id,
            )
        frames = dataset.frames()
        sql_export = VideoFrameDatasetExport(
            session=session, dataset_id=dataset.dataset_id, samples=frames
        )
        export_locally(sql_export, tmp_path / "expected")

        LocalExportTransport().export(
            collection_id=frames.collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=ExportTask(
                export_format=export_format,
                output_path=tmp_path / "export",
                annotation_collection_id=None,
            ),
        )

        expected_files = _read_files(path=tmp_path / "expected")
        assert expected_files
        assert _read_files(path=tmp_path / "export") == expected_files

    def test_export__video_frame_images(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        dataset = VideoDataset.create(name="videos")
        video_path = create_video_file(tmp_path / "a.mp4", width=8, height=8, num_frames=2, fps=1)
        create_video_with_frames(
            session=session,
            collection_id=dataset.collection_id,
            video=VideoStub(path=str(video_path), width=8, height=8, duration_s=2.0, fps=1.0),
        )
        frames = dataset.frames()
        VideoFrameDatasetExport(
            session=session, dataset_id=dataset.dataset_id, samples=frames
        ).to_image_files(output_dir=tmp_path / "expected", extension=".jpg")

        LocalExportTransport().export(
            collection_id=frames.collection_id,
            request=SampleQueryRequest(),
            limit=None,
            task=ExportTask(
                export_format=ExportFormat.VIDEO_FRAME_IMAGES,
                output_path=tmp_path / "export",
                annotation_collection_id=None,
                image_extension=".jpg",
            ),
        )

        exported = _read_files(path=tmp_path / "export")
        assert sorted(exported) == ["a-0-mp4.jpg", "a-1-mp4.jpg"]
        assert exported == _read_files(path=tmp_path / "expected")

    def test_export__video_frames_format_not_supported(self, tmp_path: Path) -> None:
        dataset = VideoDataset.create(name="videos")
        frames = dataset.frames()

        with pytest.raises(ValueError, match=r"is not supported for video frames"):
            LocalExportTransport().export(
                collection_id=frames.collection_id,
                request=SampleQueryRequest(),
                limit=None,
                task=ExportTask(
                    export_format=ExportFormat.CLASSIFICATION_CSV,
                    output_path=tmp_path / "export.csv",
                    annotation_collection_id=None,
                ),
            )

    def test_export__sample_type_not_supported(self, tmp_path: Path) -> None:
        session = db_manager.persistent_session()
        collection_id = create_collection(
            session=session, sample_type=SampleType.GROUP
        ).collection_id

        with pytest.raises(ValueError, match=r"Export of group collections is not supported"):
            LocalExportTransport().export(
                collection_id=collection_id,
                request=SampleQueryRequest(),
                limit=None,
                task=_coco_export_task(output_path=tmp_path / "coco.json"),
            )

    def test_export__collection_not_found(self, tmp_path: Path) -> None:
        with pytest.raises(NotFoundError, match=r"does not exist"):
            LocalExportTransport().export(
                collection_id=uuid4(),
                request=SampleQueryRequest(),
                limit=None,
                task=_coco_export_task(output_path=tmp_path / "coco.json"),
            )


def _coco_export_task(output_path: Path) -> ExportTask:
    return ExportTask(
        export_format=ExportFormat.OBJECT_DETECTION_COCO,
        output_path=output_path,
        annotation_collection_id=None,
    )


def _read_files(path: Path) -> dict[str, bytes]:
    if path.is_file():
        return {"": path.read_bytes()}
    return {
        str(file.relative_to(path)): file.read_bytes() for file in path.rglob("*") if file.is_file()
    }
