from __future__ import annotations

import json
import re
import ssl
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import fsspec
import pytest
from fsspec.spec import AbstractFileSystem
from labelformat.types import ParseError
from PIL import Image
from pytest_mock import MockerFixture

from lightly_studio import ImageDataset
from lightly_studio.analytics import tracking
from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.core.annotation.polygon import PolygonAnnotation
from lightly_studio.core.annotation.segmentation_mask import SegmentationMaskAnnotation
from lightly_studio.core.annotation_file_task import AnnotationFileTask
from lightly_studio.core.file_outcome_report import AllInputFilesFailedError
from lightly_studio.core.image import add_images
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    collection_resolver,
)
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport
from tests.helpers_resolvers import count_sample_embeddings


def get_coco_annotation_dict_valid() -> dict[str, Any]:
    return {
        "images": [
            {"id": 1, "file_name": "image1.jpg", "width": 640, "height": 480},
            {"id": 2, "file_name": "image2.jpg", "width": 640, "height": 480},
        ],
        "annotations": [
            {
                "id": 1,
                "image_id": 1,
                "category_id": 1,
                "bbox": [100, 100, 200, 200],
                "area": 40000,
                "iscrowd": 0,
                "segmentation": [[100, 100, 100, 200, 200, 200]],
            },
            {
                "id": 2,
                "image_id": 2,
                "category_id": 2,
                "bbox": [150, 150, 250, 250],
                "area": 62500,
                "iscrowd": 0,
                "segmentation": [[150, 150, 150, 250, 250, 250]],
            },
        ],
        "categories": [{"id": 1, "name": "cat"}, {"id": 2, "name": "dog"}],
    }


class TestDataset:
    def test_add_samples_from_coco__details_valid(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        # Run the test
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
        )
        assert dataset.name == "test_dataset"
        samples = list(dataset)
        samples = sorted(samples, key=lambda sample: sample.file_path_abs)

        assert len(samples) == 2
        assert {s.file_name for s in samples} == {"image1.jpg", "image2.jpg"}
        assert all(
            count_sample_embeddings(session=db_manager.persistent_session(), sample_id=s.sample_id)
            == 1
            for s in samples
        )  # Embeddings should be generated

        # Verify the first sample and annotation
        annotation = samples[0].annotations[0]
        assert isinstance(annotation, ObjectDetectionAnnotation)
        assert annotation.height == 200
        assert annotation.width == 200
        assert annotation.x == 100
        assert annotation.y == 100
        assert annotation.class_name == "cat"

        # Verify the second sample and annotation
        annotation = samples[1].annotations[0]
        assert isinstance(annotation, ObjectDetectionAnnotation)
        assert annotation.height == 250
        assert annotation.width == 250
        assert annotation.x == 150
        assert annotation.y == 150
        assert annotation.class_name == "dog"

    def test_add_samples_from_coco__tracks_ingest(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
        tmp_path: Path,
    ) -> None:
        mock_track = mocker.patch.object(tracking, "track")
        example_path = tmp_path / "dataset_examples"
        example_path.mkdir()
        annotations_path = example_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(example_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(annotations_json=annotations_path, images_path=images_path)

        mock_track.assert_called_once_with(
            event="samples_ingested",
            properties={"source": "example", "sample_type": "image", "format": "coco"},
        )

    def test_add_samples_from_coco__failed_ingest_not_tracked(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
        tmp_path: Path,
    ) -> None:
        mock_track = mocker.patch.object(tracking, "track")
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(FileNotFoundError):
            dataset.add_samples_from_coco(
                annotations_json=tmp_path / "missing.json", images_path=images_path
            )

        mock_track.assert_not_called()

    def test_add_samples_from_coco__valid_bbox(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
        )
        assert len(list(dataset)) == 2

    def test_add_samples_from_coco__valid_insseg(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )
        assert len(list(dataset)) == 2

    def test_add_samples_from_coco__instance_segmentation_polygon_and_rle(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(
            json.dumps(
                _coco_dict_polygon_and_rle(
                    polygon_segmentation=[[1, 1, 5, 1, 5, 5], [6, 6, 9, 6, 9, 9]]
                )
            )
        )
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        assert _polygons_and_mask_counts(dataset=dataset) == (
            [[[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)], [(6.0, 6.0), (9.0, 6.0), (9.0, 9.0)]]],
            1,
        )

    def test_add_samples_from_coco__deprecated_annotation_type(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(
            json.dumps(_coco_dict_polygon_and_rle(polygon_segmentation=[[1, 1, 5, 1, 5, 5]]))
        )
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.warns(DeprecationWarning, match="annotation_type is deprecated") as record:
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
            )

        assert record[0].filename == __file__
        assert len(_polygons_and_mask_counts(dataset=dataset)[0]) == 1

    def test_add_samples_from_coco__both_parameters(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match="not both"):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_type=AnnotationType.SEGMENTATION_MASK,
                annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
            )

    def test_add_samples_from_coco__limit(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            limit=1,
        )

        samples = list(dataset)
        assert len(samples) == 1
        assert samples[0].file_name == "image1.jpg"

    def test_add_samples_from_coco__limit_invalid(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match=r"limit must be greater than 0"):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                limit=-1,
            )

    def test_add_samples_from_coco__invalid_annotation_arg(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with (
            pytest.warns(DeprecationWarning, match="annotation_type is deprecated"),
            pytest.raises(ValueError, match=r"Invalid annotation type: .*CLASSIFICATION"),
        ):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_type=AnnotationType.CLASSIFICATION,
            )

    def test_add_samples_from_coco__broken_structure(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_annotation_dict_broken_struct = {
            "images": [
                {"id": 1, "file_name": "image1.jpg", "width": 640, "height": 480},
                {"id": 2, "file_name": "image2.jpg", "width": 640, "height": 480},
            ],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_annotation_dict_broken_struct))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(KeyError, match="'categories'"):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__broken_categories(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_annotation_dict_broken_categories = get_coco_annotation_dict_valid()
        coco_annotation_dict_broken_categories["categories"] = [
            {"id": 1, "name": "cat"},
            {"id": 3, "name": "dog"},
        ]
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_annotation_dict_broken_categories))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(KeyError, match="2"):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__broken_image(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_annotation_dict_broken_image = get_coco_annotation_dict_valid()
        coco_annotation_dict_broken_image["images"][1]["id"] = 3

        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_annotation_dict_broken_image))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(KeyError, match="2"):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__bbox_on_broken_seg(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_annotation_dict_broken_seg = get_coco_annotation_dict_valid()
        coco_annotation_dict_broken_seg["annotations"][0]["segmentation"] = [
            [100, 100, 100, 200, 200]
        ]  # 5 instead of 6

        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_annotation_dict_broken_seg))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
        )
        assert len(list(dataset)) == 2

    def test_add_samples_from_coco__bbox_on_broken_bbox(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_annotation_dict_broken_bbox = get_coco_annotation_dict_valid()
        coco_annotation_dict_broken_bbox["annotations"][0]["bbox"] = [100, 100, 200]  # 3 instead 4

        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_annotation_dict_broken_bbox))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(IndexError):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__insseg_on_broken_seg(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_annotation_dict_broken_seg = get_coco_annotation_dict_valid()
        coco_annotation_dict_broken_seg["annotations"][0]["segmentation"] = [
            [100, 100, 100, 200, 200]
        ]  # 5 instead of 6

        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_annotation_dict_broken_seg))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            ParseError, match=re.escape("Invalid polygon with 5 points: [100, 100, 100, 200, 200]")
        ):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
            )

    def test_add_samples_from_coco__insseg_on_broken_bbox(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_annotation_dict_broken_bbox = get_coco_annotation_dict_valid()
        coco_annotation_dict_broken_bbox["annotations"][0]["bbox"] = [100, 100, 200]  # 3 instead 4

        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_annotation_dict_broken_bbox))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )
        assert len(list(dataset)) == 2

    def test_add_samples_from_coco__corrupted_json(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text("{ this is not valid json }")
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(json.JSONDecodeError):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    # TODO(Jonas 9/25): This case should be revisited in the future --> should warn and assert to 1
    def test_add_samples_from_coco__images_missing(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = tmp_path / "images"
        images_path.mkdir()
        # The annotations reference image1.jpg and image2.jpg, but only image1.jpg is on disk.
        _create_sample_images([images_path / "image1.jpg"])

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
        )
        # The missing image2.jpg is recorded as missing and skipped; only image1.jpg is added.
        assert len(list(dataset)) == 1

    def test_add_samples_from_coco__non_dir(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = tmp_path / "images"

        dataset = ImageDataset.create(name="test_dataset")
        # The images directory does not exist, so every referenced file is missing and the
        # run raises loudly instead of silently adding nothing.
        with pytest.raises(AllInputFilesFailedError):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )
        assert len(list(dataset)) == 0

    def test_add_samples_from_coco__annotations_json_no_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        images_path = tmp_path / "images"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            FileNotFoundError, match=f"COCO annotations json file not found: '{annotations_path}'"
        ):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__annotations_json_parent_is_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        (tmp_path / "file").write_text("")
        annotations_path = tmp_path / "file" / "annotations.json"
        images_path = tmp_path / "images"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            FileNotFoundError, match=f"COCO annotations json file not found: '{annotations_path}'"
        ):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__annotations_json_access_error(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        # The base `isfile` returns False for every error, as in s3fs. A TLS error
        # must not become a "file not found" error.
        fs = AbstractFileSystem()
        mocker.patch.object(
            fs, "info", side_effect=ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED")
        )
        mocker.patch.object(fsspec.core, "url_to_fs", return_value=(fs, "bucket/annotations.json"))

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ssl.SSLCertVerificationError, match="CERTIFICATE_VERIFY_FAILED"):
            dataset.add_samples_from_coco(
                annotations_json="s3://bucket/annotations.json",
                images_path="s3://bucket/images",
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__annotations_json_wrong_suffix(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.invalid_suffix"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = tmp_path / "images"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            FileNotFoundError, match=f"COCO annotations json file not found: '{annotations_path}'"
        ):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            )

    def test_add_samples_from_coco__dont_embed(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        # Run the test
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            embed=False,
        )

        # Check that an embedding was not created
        samples = list(dataset)
        assert all(
            count_sample_embeddings(
                session=db_manager.persistent_session(), sample_id=sample.sample_id
            )
            == 0
            for sample in samples
        )

    def test_add_samples_from_coco__tags_created_for_split(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create()
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            split="train",
        )

        samples = list(dataset)
        assert len(samples) == 2

        assert all("train" in s.tags for s in samples)

    def test_add_samples_from_coco__no_tags_without_split(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create()
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
        )

        samples = list(dataset)
        assert len(samples) == 2

        assert len(samples[0].tags) == 0
        assert len(samples[1].tags) == 0

    def test_add_samples_from_coco__tags_created_for_tag_depth(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        coco_dict = {
            "images": [
                {"id": 1, "file_name": "dogs/husky/image1.jpg", "width": 640, "height": 480},
                {"id": 2, "file_name": "cats/image2.jpg", "width": 640, "height": 480},
                {"id": 3, "file_name": "image3.jpg", "width": 640, "height": 480},
            ],
            "annotations": [
                {
                    "id": 1,
                    "image_id": 1,
                    "category_id": 1,
                    "bbox": [10, 10, 20, 20],
                    "area": 400,
                    "iscrowd": 0,
                    "segmentation": [[10, 10, 10, 20, 20, 20]],
                },
            ],
            "categories": [{"id": 1, "name": "cat"}],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_dict))
        images_path = tmp_path / "images"
        _create_sample_images(
            [
                images_path / "dogs" / "husky" / "image1.jpg",
                images_path / "cats" / "image2.jpg",
                images_path / "image3.jpg",
            ]
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            tag_depth=2,
            split="train",
            embed=False,
        )

        samples = list(dataset)
        assert len(samples) == 3
        name_to_tags = {Path(s.file_name).name: s.tags for s in samples}
        # Directory tags are added on top of the "train" split tag.
        assert name_to_tags["image1.jpg"] == {"train", "dogs", "husky"}
        assert name_to_tags["image2.jpg"] == {"train", "cats"}
        assert name_to_tags["image3.jpg"] == {"train"}

    @pytest.mark.usefixtures("patch_collection")
    def test_add_samples_from_coco__tags_kept_when_embedding_fails(
        self,
        mocker: MockerFixture,
        tmp_path: Path,
    ) -> None:
        coco_dict = {
            "images": [
                {"id": 1, "file_name": "dogs/image1.jpg", "width": 640, "height": 480},
            ],
            "annotations": [],
            "categories": [{"id": 1, "name": "cat"}],
        }
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_dict))
        images_path = tmp_path / "images"
        _create_sample_images(image_paths=[images_path / "dogs" / "image1.jpg"])
        mocker.patch.object(LocalIngestionTransport, "embed_images", side_effect=RuntimeError)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(RuntimeError):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
                tag_depth=1,
                split="train",
                embed=True,
                embed_annotations=False,
            )

        (sample,) = list(dataset)
        assert sample.tags == {"train", "dogs"}

    @pytest.mark.parametrize("tag_depth", [-1, -5])
    def test_add_samples_from_coco__invalid_tag_depth(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        tag_depth: int,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match="tag_depth must be non-negative"):
            dataset.add_samples_from_coco(
                annotations_json=annotations_path,
                images_path=images_path,
                annotation_task=AnnotationFileTask.OBJECT_DETECTION,
                tag_depth=tag_depth,
            )

    def test_add_samples_from_coco__coverage_includes_zero_detection_image(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        """Coverage must include images with no annotations (zero-detection case)."""
        coco_dict = get_coco_annotation_dict_valid()
        coco_dict["images"].append(
            {"id": 3, "file_name": "image3.jpg", "width": 640, "height": 480}
        )
        (tmp_path / "annotations.json").write_text(json.dumps(coco_dict))
        images_path = tmp_path / "images"
        images_path.mkdir()
        _create_sample_images([images_path / f"image{i}.jpg" for i in range(1, 4)])

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=tmp_path / "annotations.json",
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            embed=False,
        )

        samples = list(dataset)
        cov_id = collection_resolver.get_or_create_child_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_type=SampleType.ANNOTATION,
        )
        covered = set(
            annotation_collection_coverage_resolver.list_by_collection_id(
                session=db_manager.persistent_session(), annotation_collection_id=cov_id
            )
        )
        assert covered == {s.sample_id for s in samples}

    def test_add_samples_from_coco__annotation_source(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            embed=False,
            annotation_source="ground_truth",
        )

        annotations = [a for sample in dataset for a in sample.annotations]
        assert len(annotations) == 2
        assert all(a.annotation_source == "ground_truth" for a in annotations)

    def test_add_samples_from_coco__default_annotation_source(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path=images_path,
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            embed=False,
        )

        annotations = [a for sample in dataset for a in sample.annotations]
        assert len(annotations) == 2
        assert all(a.annotation_source == "annotation" for a in annotations)

    def test_add_samples_from_coco__relative_local_images_path_normalized_to_absolute(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(get_coco_annotation_dict_valid()))
        # This test covers relative-path normalization, not file existence: the referenced
        # files do not exist on disk, so treat every file as present.
        mocker.patch.object(add_images, "_file_exists", return_value=True)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco(
            annotations_json=annotations_path,
            images_path="images",
            annotation_task=AnnotationFileTask.OBJECT_DETECTION,
            embed=False,
        )

        samples = list(dataset)
        assert len(samples) == 2
        assert Path(samples[0].file_path_abs).is_absolute()
        assert Path(samples[1].file_path_abs).is_absolute()


def _coco_dict_polygon_and_rle(polygon_segmentation: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Return a COCO dict with one polygon annotation and one RLE annotation."""
    return {
        "images": [{"id": 1, "file_name": "image1.jpg", "width": 10, "height": 10}],
        "annotations": [
            {
                "id": 1,
                "image_id": 1,
                "category_id": 1,
                "bbox": [1, 1, 8, 8],
                "area": 20,
                "iscrowd": 0,
                "segmentation": polygon_segmentation,
            },
            {
                "id": 2,
                "image_id": 1,
                "category_id": 1,
                "bbox": [0, 0, 10, 2],
                "area": 10,
                "iscrowd": 0,
                "segmentation": {"counts": [20, 10, 70], "size": [10, 10]},
            },
        ],
        "categories": [{"id": 1, "name": "cat"}],
    }


def _polygons_and_mask_counts(dataset: ImageDataset) -> tuple[list[Polygons], int]:
    annotations = [a for sample in dataset for a in sample.annotations]
    polygons = [a.polygons for a in annotations if isinstance(a, PolygonAnnotation)]
    mask_count = sum(isinstance(a, SegmentationMaskAnnotation) for a in annotations)
    return polygons, mask_count


def _create_sample_images(image_paths: list[Path]) -> None:
    for image_path in image_paths:
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10)).save(image_path)


def _create_valid_samples(path: Path) -> Path:
    images_path = path / "images"
    images_path.mkdir()
    _create_sample_images(
        [
            images_path / "image1.jpg",
            images_path / "image2.jpg",
        ]
    )
    return images_path
