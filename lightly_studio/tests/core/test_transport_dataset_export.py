from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pytest_mock import MockerFixture
from sqlmodel import select

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset_query import ImageSampleField, OrderByField
from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.core.transport_dataset_export import (
    TransportImageDatasetExport,
    TransportVideoFrameDatasetExport,
)
from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.database import db_manager
from lightly_studio.export.dataset_export import DatasetExport
from lightly_studio.export.image_dataset_export import ImageDatasetExport
from lightly_studio.export.video_frame_dataset_export import VideoFrameDatasetExport
from lightly_studio.models.export_format import ExportFormat
from lightly_studio.models.export_task import ExportTask
from lightly_studio.models.query_expr import (
    FieldRef,
    IntegerExpr,
    OrdinalComparisonOperator,
    QueryExpr,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.transport import active_transport
from lightly_studio.transport.local.local_export_transport import LocalExportTransport
from tests.helpers_resolvers import create_image


@pytest.mark.usefixtures("patch_collection")
class TestTransportImageDatasetExport:
    @pytest.mark.parametrize(
        ("export_samples", "export_format", "annotation_collection_id"),
        [
            (
                lambda export, path, collection_id: export.to_coco_object_detections(
                    output_json=path, annotation_collection_id=collection_id
                ),
                ExportFormat.OBJECT_DETECTION_COCO,
                None,
            ),
            (
                lambda export, path, collection_id: export.to_yolo_object_detections(
                    output_folder=path, annotation_collection_id=collection_id
                ),
                ExportFormat.OBJECT_DETECTION_YOLO,
                uuid4(),
            ),
            (
                lambda export, path, collection_id: export.to_coco_instance_segmentation(
                    output_json=path, annotation_collection_id=collection_id
                ),
                ExportFormat.SEGMENTATION_MASK_COCO,
                None,
            ),
            (
                lambda export, path, collection_id: export.to_yolo_instance_segmentation(
                    output_folder=path, annotation_collection_id=collection_id
                ),
                ExportFormat.INSTANCE_SEGMENTATION_YOLO,
                uuid4(),
            ),
            (
                lambda export, path, collection_id: export.to_pascalvoc_segmentation_mask(
                    output_folder=path, annotation_collection_id=collection_id
                ),
                ExportFormat.PASCAL_VOC,
                None,
            ),
            (
                lambda export, path, collection_id: export.to_csv_classifications(
                    output_csv=path, annotation_collection_id=collection_id
                ),
                ExportFormat.CLASSIFICATION_CSV,
                uuid4(),
            ),
            (
                lambda export, path, _: export.to_coco_captions(output_json=path),
                ExportFormat.CAPTION_COCO,
                None,
            ),
        ],
    )
    def test_export(
        self,
        mocker: MockerFixture,
        tmp_path: Path,
        export_samples: Callable[[TransportImageDatasetExport, Path, UUID | None], None],
        export_format: ExportFormat,
        annotation_collection_id: UUID | None,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        query = dataset.match(ImageSampleField.width > 10)
        transport = mocker.patch.object(active_transport, "get_transport").return_value
        track = mocker.patch.object(tracking, "track")
        export = TransportImageDatasetExport(dataset_id=dataset.dataset_id, query=query)

        export_samples(export, tmp_path / "export", annotation_collection_id)

        transport.export.export.assert_called_once_with(
            collection_id=dataset.collection_id,
            request=SampleQueryRequest(
                query_expr=QueryExpr(
                    match_expr=IntegerExpr(
                        field=FieldRef(table="image", name="width"),
                        operator=OrdinalComparisonOperator.GT,
                        value=10,
                    )
                )
            ),
            limit=None,
            task=ExportTask(
                export_format=export_format,
                output_path=tmp_path / "export",
                annotation_collection_id=annotation_collection_id,
            ),
        )
        track.assert_called_once_with(
            event="export_triggered",
            properties={"source": "sdk", "export_format": export_format.value, "remote": True},
        )
        assert export.samples is query

    @pytest.mark.parametrize(
        ("export_samples", "output_path"),
        [
            (lambda export: export.to_coco_object_detections(), Path("coco_export.json")),
            (lambda export: export.to_coco_instance_segmentation(), Path("coco_export.json")),
            (lambda export: export.to_csv_classifications(), Path("classification_export.csv")),
            (lambda export: export.to_coco_captions(), Path("coco_export.json")),
        ],
    )
    def test_export__default_path(
        self,
        mocker: MockerFixture,
        export_samples: Callable[[TransportImageDatasetExport], None],
        output_path: Path,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        transport = mocker.patch.object(active_transport, "get_transport").return_value

        export_samples(
            TransportImageDatasetExport(dataset_id=dataset.dataset_id, query=dataset.query())
        )

        assert transport.export.export.call_args.kwargs["task"].output_path == output_path

    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    @pytest.mark.parametrize(
        ("export_samples", "local_export_method"),
        [
            (
                lambda export, path: export.to_coco_object_detections(output_json=path),
                (DatasetExport, "to_coco_object_detections"),
            ),
            (
                lambda export, path: export.to_yolo_object_detections(output_folder=path),
                (DatasetExport, "to_yolo_object_detections"),
            ),
            (
                lambda export, path: export.to_coco_instance_segmentation(output_json=path),
                (DatasetExport, "to_coco_instance_segmentation"),
            ),
            (
                lambda export, path: export.to_yolo_instance_segmentation(output_folder=path),
                (DatasetExport, "to_yolo_instance_segmentation"),
            ),
            (
                lambda export, path: export.to_pascalvoc_segmentation_mask(output_folder=path),
                (DatasetExport, "to_pascalvoc_segmentation_mask"),
            ),
            (
                lambda export, path: export.to_csv_classifications(output_csv=path),
                (ImageDatasetExport, "to_csv_classifications"),
            ),
        ],
    )
    def test_export__unsupported_query(
        self,
        mocker: MockerFixture,
        tmp_path: Path,
        export_samples: Callable[[TransportImageDatasetExport, Path], None],
        local_export_method: tuple[type[DatasetExport], str],
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        query = dataset.query().filter_by_sample_ids(select(SampleTable.sample_id))
        export_locally = mocker.patch.object(*local_export_method)
        transport_export = mocker.spy(LocalExportTransport, "export")

        export_samples(
            TransportImageDatasetExport(dataset_id=dataset.dataset_id, query=query),
            tmp_path / "export",
        )

        export_locally.assert_called_once_with(mocker.ANY, tmp_path / "export", None)
        transport_export.assert_not_called()

    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    def test_export__unsupported_query__captions(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        query = dataset.query().filter_by_sample_ids(select(SampleTable.sample_id))
        export_locally = mocker.patch.object(ImageDatasetExport, "to_coco_captions")
        transport_export = mocker.spy(LocalExportTransport, "export")
        track = mocker.patch.object(tracking, "track")

        TransportImageDatasetExport(dataset_id=dataset.dataset_id, query=query).to_coco_captions(
            output_json=tmp_path / "captions.json"
        )

        export_locally.assert_called_once_with(output_json=tmp_path / "captions.json")
        transport_export.assert_not_called()
        track.assert_called_once_with(
            event="export_triggered",
            properties={"source": "sdk", "export_format": "caption_coco", "remote": False},
        )

    def test_export__ordered_and_sliced_query(self, mocker: MockerFixture, tmp_path: Path) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        create_image(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            file_path_abs="/a.png",
            width=20,
        )
        create_image(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            file_path_abs="/b.png",
            width=10,
        )
        query = dataset.query().order_by(OrderByField(ImageSampleField.width))[1:]
        ImageDatasetExport(
            session=db_manager.persistent_session(), dataset_id=dataset.dataset_id, samples=query
        ).to_coco_object_detections(output_json=tmp_path / "sql.json")
        transport_export = mocker.spy(LocalExportTransport, "export")

        TransportImageDatasetExport(
            dataset_id=dataset.dataset_id, query=query
        ).to_coco_object_detections(output_json=tmp_path / "coco.json")

        coco = json.loads((tmp_path / "coco.json").read_text())
        assert coco == json.loads((tmp_path / "sql.json").read_text())
        assert [image["file_name"] for image in coco["images"]] == ["/a.png"]
        transport_export.assert_called_once()


@pytest.mark.usefixtures("patch_collection")
class TestTransportVideoFrameDatasetExport:
    def test_to_pascalvoc_segmentation_mask(self, mocker: MockerFixture, tmp_path: Path) -> None:
        frames = VideoDataset.create(name="test_dataset").frames()
        transport = mocker.patch.object(active_transport, "get_transport").return_value

        TransportVideoFrameDatasetExport(
            dataset_id=frames.dataset_id, query=frames.query()[:2]
        ).to_pascalvoc_segmentation_mask(output_folder=tmp_path)

        transport.export.export.assert_called_once_with(
            collection_id=frames.collection_id,
            request=SampleQueryRequest(),
            limit=2,
            task=ExportTask(
                export_format=ExportFormat.PASCAL_VOC,
                output_path=tmp_path,
                annotation_collection_id=None,
            ),
        )

    @pytest.mark.filterwarnings("ignore:filter_by_sample_ids is deprecated:DeprecationWarning")
    def test_to_pascalvoc_segmentation_mask__unsupported_query(
        self, mocker: MockerFixture, tmp_path: Path
    ) -> None:
        frames = VideoDataset.create(name="test_dataset").frames()
        query = frames.query().filter_by_sample_ids(select(SampleTable.sample_id))
        export_locally = mocker.patch.object(DatasetExport, "to_pascalvoc_segmentation_mask")
        export = TransportVideoFrameDatasetExport(dataset_id=frames.dataset_id, query=query)

        export.to_pascalvoc_segmentation_mask(output_folder=tmp_path)

        export_locally.assert_called_once_with(mocker.ANY, tmp_path, None)
        assert isinstance(export_locally.call_args.args[0], VideoFrameDatasetExport)
