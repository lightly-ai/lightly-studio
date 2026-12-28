from __future__ import annotations

import json
import logging
import re
from argparse import ArgumentParser
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml
from labelformat.errors import YOLOLabelError
from labelformat.model.binary_mask_segmentation import BinaryMaskSegmentation
from labelformat.model.bounding_box import BoundingBox
from labelformat.model.category import Category
from labelformat.model.image import Image as LabelformatImage
from labelformat.model.instance_segmentation import (
    ImageInstanceSegmentation,
    InstanceSegmentationInput,
    SingleInstanceSegmentation,
)
from numpy.typing import NDArray
from PIL import Image
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.core.annotation.polygon import PolygonAnnotation
from lightly_studio.core.annotation.segmentation_mask import SegmentationMaskAnnotation
from lightly_studio.core.annotation_file_task import AnnotationFileTask
from lightly_studio.core.image import add_annotations
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    annotation_resolver,
    collection_resolver,
)
from tests.helpers_resolvers import count_sample_embeddings, create_image

IMAGE_SIZE = 10


def _coco_dict_with(file_names: list[str]) -> dict[str, Any]:
    return {
        "images": [
            {"id": i + 1, "file_name": fn, "width": 640, "height": 480}
            for i, fn in enumerate(file_names)
        ],
        "annotations": [
            {
                "id": i + 1,
                "image_id": i + 1,
                "category_id": 1,
                "bbox": [10, 10, 20, 20],
                "area": 400,
                "iscrowd": 0,
                "segmentation": [[10, 10, 10, 30, 30, 30]],
            }
            for i in range(len(file_names))
        ],
        "categories": [{"id": 1, "name": "cat"}],
    }


def _create_sample_images(image_paths: Sequence[Path]) -> None:
    for image_path in image_paths:
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE)).save(image_path)


def _create_mask(mask_path: Path, mask: NDArray[np.uint8]) -> None:
    mask_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(mask).save(mask_path)


def _setup_dataset_with_images(tmp_path: Path, file_names: list[str]) -> tuple[ImageDataset, Path]:
    images_path = tmp_path / "images"
    images_path.mkdir()
    _create_sample_images([images_path / fn for fn in file_names])
    dataset = ImageDataset.create(name="test_dataset")
    dataset.add_images_from_path(path=images_path, embed=False)
    return dataset, images_path


def _setup_yolo_dataset(
    tmp_path: Path, image_size: tuple[int, int], label_text: str
) -> tuple[ImageDataset, Path]:
    """Create a dataset with train/images/image1.jpg and write its YOLO labels, not imported."""
    yaml_path = tmp_path / "data.yaml"
    yaml_path.write_text(yaml.dump({"train": "../train/images", "nc": 1, "names": ["class_0"]}))
    images_path = tmp_path / "train" / "images"
    labels_path = tmp_path / "train" / "labels"
    images_path.mkdir(parents=True)
    labels_path.mkdir(parents=True)
    Image.new("RGB", image_size).save(images_path / "image1.jpg")
    (labels_path / "image1.txt").write_text(label_text)
    dataset = ImageDataset.create(name="test_dataset")
    dataset.add_images_from_path(path=images_path, embed=False)
    return dataset, yaml_path


class _MaskInput(InstanceSegmentationInput):
    """A custom labelformat input with one image and one mask."""

    def __init__(self, filename: str, confidence: float) -> None:
        self._image = LabelformatImage(id=0, filename=filename, width=IMAGE_SIZE, height=IMAGE_SIZE)
        self._category = Category(id=0, name="cat")
        self._confidence = confidence

    @staticmethod
    def add_cli_arguments(parser: ArgumentParser) -> None:
        raise NotImplementedError

    def get_categories(self) -> Iterable[Category]:
        return [self._category]

    def get_images(self) -> Iterable[LabelformatImage]:
        return [self._image]

    def get_labels(self) -> Iterable[ImageInstanceSegmentation]:
        # The first 2 pixels of the first row.
        segmentation = BinaryMaskSegmentation.from_rle(
            rle_row_wise=[0, 2, IMAGE_SIZE * IMAGE_SIZE - 2],
            width=IMAGE_SIZE,
            height=IMAGE_SIZE,
            bounding_box=BoundingBox(xmin=0, ymin=0, xmax=2, ymax=1),
        )
        yield ImageInstanceSegmentation(
            image=self._image,
            objects=[
                SingleInstanceSegmentation(
                    category=self._category,
                    segmentation=segmentation,
                    confidence=self._confidence,
                )
            ],
        )


class TestDataset:
    def test_add_annotations_from_coco__appends_to_existing_images(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg", "image2.jpg"])
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(_coco_dict_with(["image1.jpg", "image2.jpg"])))

        dataset.add_annotations_from_coco(
            annotations_json=annotations_path,
            images_root=images_path,
            annotation_source="ground_truth",
        )

        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="ground_truth",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 2

        # The annotation source is readable on each annotation.
        sample_annotations = [a for sample in dataset for a in sample.annotations]
        assert len(sample_annotations) == 2
        assert all(a.annotation_source == "ground_truth" for a in sample_annotations)

        cov_id = collection_resolver.get_or_create_child_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_type=SampleType.ANNOTATION,
            name="ground_truth",
        )
        covered = set(
            annotation_collection_coverage_resolver.list_by_collection_id(
                session=db_manager.persistent_session(), annotation_collection_id=cov_id
            )
        )
        assert covered == {s.sample_id for s in dataset}

    def test_add_annotations_from_coco__same_annotation_source_appends(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg", "image2.jpg"])
        first_path = tmp_path / "first.json"
        first_path.write_text(json.dumps(_coco_dict_with(["image1.jpg"])))
        second_path = tmp_path / "second.json"
        second_path.write_text(json.dumps(_coco_dict_with(["image2.jpg"])))

        dataset.add_annotations_from_coco(
            annotations_json=first_path, images_root=images_path, annotation_source="gt"
        )
        dataset.add_annotations_from_coco(
            annotations_json=second_path, images_root=images_path, annotation_source="gt"
        )

        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="gt",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 2

    def test_add_annotations_from_coco__different_annotation_sources_separate_collections(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg"])
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(_coco_dict_with(["image1.jpg"])))

        dataset.add_annotations_from_coco(
            annotations_json=annotations_path, images_root=images_path, annotation_source="gt"
        )
        dataset.add_annotations_from_coco(
            annotations_json=annotations_path, images_root=images_path, annotation_source="model_A"
        )

        gt_result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="gt",
            parent_collection_id=dataset.collection_id,
        )
        model_result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="model_A",
            parent_collection_id=dataset.collection_id,
        )
        assert len(gt_result.annotations) == 1
        assert len(model_result.annotations) == 1
        gt_ids = {a.sample_id for a in gt_result.annotations}
        model_ids = {a.sample_id for a in model_result.annotations}
        assert gt_ids.isdisjoint(model_ids)

    def test_add_annotations_from_coco__warns_on_missing_images(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg"])
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(_coco_dict_with(["image1.jpg", "missing.jpg"])))

        with caplog.at_level(logging.WARNING):
            dataset.add_annotations_from_coco(
                annotations_json=annotations_path, images_root=images_path, annotation_source="gt"
            )

        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert any(
            "skipped 1 annotation" in r.getMessage() and "missing.jpg" in r.getMessage()
            for r in warnings
        )

        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="gt",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 1

    def test_add_annotations_from_coco__no_matching_images_creates_no_annotation_source(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        # With embed_annotations defaulting to True, adding annotations that match no images
        # (e.g. a wrong images_root) must not leave behind an empty annotation source via the
        # embed path.
        dataset, _ = _setup_dataset_with_images(tmp_path, ["image1.jpg"])
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(_coco_dict_with(["image1.jpg"])))

        dataset.add_annotations_from_coco(
            annotations_json=annotations_path,
            images_root=tmp_path / "wrong_root",
            annotation_source="gt",
        )

        assert (
            collection_resolver.get_by_name(
                session=db_manager.persistent_session(),
                name="gt",
                parent_collection_id=dataset.collection_id,
            )
            is None
        )

    def test_add_annotations_from_coco__instance_segmentation(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg"])
        coco_dict = _coco_dict_with(["image1.jpg"])
        coco_dict["annotations"][0]["segmentation"] = [[1, 1, 5, 1, 5, 5], [6, 6, 9, 6, 9, 9]]
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text(json.dumps(coco_dict))

        dataset.add_annotations_from_coco(
            annotations_json=annotations_path,
            images_root=images_path,
            annotation_source="seg",
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        (sample,) = list(dataset)
        (annotation,) = sample.annotations
        assert isinstance(annotation, PolygonAnnotation)
        assert annotation.polygons == [
            [(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)],
            [(6.0, 6.0), (9.0, 6.0), (9.0, 9.0)],
        ]

    def test_add_annotations_from_yolo__loads_split_annotations(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(
            yaml.dump(
                {"train": "../train/images", "val": "../val/images", "nc": 1, "names": ["class_0"]}
            )
        )
        images_path = tmp_path / "train" / "images"
        labels_path = tmp_path / "train" / "labels"
        labels_path.mkdir(parents=True, exist_ok=True)
        _create_sample_images([images_path / "image1.jpg", images_path / "image2.jpg"])
        for fn in ("image1.txt", "image2.txt"):
            (labels_path / fn).write_text("0 0.5 0.5 0.4 0.4\n")

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path, embed=False)
        dataset.add_annotations_from_yolo(
            data_yaml=yaml_path, annotation_source="model_A", input_split="train"
        )

        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="model_A",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 2

    @pytest.mark.parametrize(
        ("label_line", "expected_confidence"),
        [
            ("0 0.5 0.5 0.4 0.4 0.9", 0.9),
            ("0 0.5 0.5 0.4 0.4", None),
        ],
    )
    def test_add_annotations_from_yolo__box_confidence(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        label_line: str,
        expected_confidence: float | None,
    ) -> None:
        dataset, yaml_path = _setup_yolo_dataset(
            tmp_path=tmp_path, image_size=(100, 50), label_text=f"{label_line}\n"
        )

        dataset.add_annotations_from_yolo(
            data_yaml=yaml_path, annotation_source="model_A", input_split="train"
        )

        (sample,) = list(dataset)
        (annotation,) = sample.annotations
        assert isinstance(annotation, ObjectDetectionAnnotation)
        assert annotation.confidence == pytest.approx(expected_confidence)

    @pytest.mark.parametrize(
        ("annotation_task", "malformed_line"),
        [
            (AnnotationFileTask.OBJECT_DETECTION, "0 0.5 abc 0.4 0.4"),
            (AnnotationFileTask.OBJECT_DETECTION, "0 0.5 0.5 0.4 0.4 1.5"),
            (AnnotationFileTask.INSTANCE_SEGMENTATION, "0 0.1 abc 0.5 0.1 0.5 0.5"),
            (AnnotationFileTask.INSTANCE_SEGMENTATION, "0 0.1 0.1 0.5 0.1 0.5 0.5 1.5"),
        ],
    )
    def test_add_annotations_from_yolo__malformed_line(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        annotation_task: AnnotationFileTask,
        malformed_line: str,
    ) -> None:
        # Line 1 is blank.
        dataset, yaml_path = _setup_yolo_dataset(
            tmp_path=tmp_path, image_size=(100, 50), label_text=f"\n{malformed_line}\n"
        )
        label_path = tmp_path / "train" / "labels" / "image1.txt"

        with pytest.raises(YOLOLabelError, match=re.escape(f"{label_path}, line 2")):
            dataset.add_annotations_from_yolo(
                data_yaml=yaml_path,
                annotation_source="model_A",
                input_split="train",
                annotation_task=annotation_task,
            )

    def test_add_annotations_from_yolo__instance_segmentation(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump({"train": "../train/images", "nc": 1, "names": ["class_0"]}))
        images_path = tmp_path / "train" / "images"
        labels_path = tmp_path / "train" / "labels"
        labels_path.mkdir(parents=True, exist_ok=True)
        images_path.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (100, 50)).save(images_path / "image1.jpg")
        (labels_path / "image1.txt").write_text("0 0.1 0.1 0.5 0.1 0.5 0.5\n")

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path, embed=False)
        dataset.add_annotations_from_yolo(
            data_yaml=yaml_path,
            annotation_source="model_A",
            input_split="train",
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        (sample,) = list(dataset)
        (annotation,) = sample.annotations
        assert isinstance(annotation, PolygonAnnotation)
        assert annotation.polygons == [[(10.0, 5.0), (50.0, 5.0), (50.0, 25.0)]]

    @pytest.mark.parametrize(
        ("label_line", "expected_confidence"),
        [
            ("0 0.1 0.1 0.5 0.1 0.5 0.5 0.9", 0.9),
            ("0 0.1 0.1 0.5 0.1 0.5 0.5", None),
        ],
    )
    def test_add_annotations_from_yolo__polygon_confidence(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        label_line: str,
        expected_confidence: float | None,
    ) -> None:
        dataset, yaml_path = _setup_yolo_dataset(
            tmp_path=tmp_path, image_size=(100, 50), label_text=f"{label_line}\n"
        )

        dataset.add_annotations_from_yolo(
            data_yaml=yaml_path,
            annotation_source="model_A",
            input_split="train",
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        (sample,) = list(dataset)
        (annotation,) = sample.annotations
        assert isinstance(annotation, PolygonAnnotation)
        assert annotation.polygons == [[(10.0, 5.0), (50.0, 5.0), (50.0, 25.0)]]
        assert annotation.confidence == pytest.approx(expected_confidence)

    def test_add_annotations_from_yolo__skips_polygon_with_two_vertices(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        dataset, yaml_path = _setup_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_text="0 0.1 0.1 0.5 0.1 0.5 0.5 0.9\n0 0.1 0.1 0.5 0.5\n",
        )

        dataset.add_annotations_from_yolo(
            data_yaml=yaml_path,
            annotation_source="model_A",
            input_split="train",
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        (sample,) = list(dataset)
        (annotation,) = sample.annotations
        assert isinstance(annotation, PolygonAnnotation)
        assert annotation.polygons == [[(10.0, 5.0), (50.0, 5.0), (50.0, 25.0)]]
        assert "Skipped 1 polygon annotations" in caplog.text

    def test_add_annotations_from_yolo__skips_broken_image(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        # YOLO opens every image during the get_labels() folder scan. A broken image must be
        # skipped (it was already recorded BROKEN at its own ingest) instead of aborting the
        # annotation run, so the readable images still get annotated.
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump({"train": "../train/images", "nc": 1, "names": ["class_0"]}))
        images_path = tmp_path / "train" / "images"
        labels_path = tmp_path / "train" / "labels"
        labels_path.mkdir(parents=True, exist_ok=True)
        _create_sample_images([images_path / "image1.jpg"])
        (labels_path / "image1.txt").write_text("0 0.5 0.5 0.4 0.4\n")

        # A broken image present in the images folder but not decodable.
        (images_path / "broken.jpg").write_bytes(b"not a real image")
        (labels_path / "broken.txt").write_text("0 0.5 0.5 0.4 0.4\n")

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path, embed=False)
        with caplog.at_level(logging.WARNING):
            dataset.add_annotations_from_yolo(
                data_yaml=yaml_path, annotation_source="model_A", input_split="train"
            )

        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert any(
            "unreadable image" in r.getMessage() and "broken.jpg" in r.getMessage()
            for r in warnings
        )

        # The readable image is still annotated despite the broken one.
        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="model_A",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 1

    def test_add_annotations_from_pascal_voc_segmentations__appends_to_existing_images(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg", "image2.jpg"])
        masks_path = tmp_path / "masks"
        # image1 contains both background and "cat" pixels -> 2 annotations.
        mask1 = np.zeros((10, 10), dtype=np.uint8)
        mask1[0, 0] = 1
        _create_mask(masks_path / "image1.png", mask1)
        # image2 contains only background -> 1 annotation.
        _create_mask(masks_path / "image2.png", np.zeros((10, 10), dtype=np.uint8))

        dataset.add_annotations_from_pascal_voc_segmentations(
            masks_path=masks_path,
            images_root=images_path,
            class_id_to_name={0: "bg", 1: "cat"},
            annotation_source="ground_truth",
        )

        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="ground_truth",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 3

        cov_id = collection_resolver.get_or_create_child_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            sample_type=SampleType.ANNOTATION,
            name="ground_truth",
        )
        covered = set(
            annotation_collection_coverage_resolver.list_by_collection_id(
                session=db_manager.persistent_session(), annotation_collection_id=cov_id
            )
        )
        assert covered == {s.sample_id for s in dataset}

    def test_add_annotations_from_pascal_voc_segmentations__warns_on_missing_images(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        # Only image1 is added to the dataset.
        images_path = tmp_path / "images"
        images_path.mkdir()
        _create_sample_images([images_path / "image1.jpg"])
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path, embed=False)

        # image2 exists on disk with a mask but was never added to the dataset.
        _create_sample_images([images_path / "image2.jpg"])
        masks_path = tmp_path / "masks"
        _create_mask(masks_path / "image1.png", np.zeros((10, 10), dtype=np.uint8))
        _create_mask(masks_path / "image2.png", np.zeros((10, 10), dtype=np.uint8))

        with caplog.at_level(logging.WARNING):
            dataset.add_annotations_from_pascal_voc_segmentations(
                masks_path=masks_path,
                images_root=images_path,
                class_id_to_name={0: "bg"},
                annotation_source="gt",
            )

        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert any(
            "skipped 1 annotation" in r.getMessage() and "image2.jpg" in r.getMessage()
            for r in warnings
        )

        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="gt",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 1

    def test_add_annotations_from_pascal_voc_segmentations__skips_broken_image(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        # Pascal VOC opens every image during the from_dirs folder scan. A broken image must be
        # skipped (it was already recorded BROKEN at its own ingest) instead of aborting the
        # annotation run, so the readable images still get annotated.
        dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg"])
        # A broken image present in the images folder but not decodable. It is dropped during
        # the folder scan before its mask is looked up, so no mask is needed.
        (images_path / "broken.jpg").write_bytes(b"not a real image")

        masks_path = tmp_path / "masks"
        _create_mask(masks_path / "image1.png", np.zeros((10, 10), dtype=np.uint8))

        with caplog.at_level(logging.WARNING):
            dataset.add_annotations_from_pascal_voc_segmentations(
                masks_path=masks_path,
                images_root=images_path,
                class_id_to_name={0: "bg"},
                annotation_source="gt",
            )

        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert any(
            "unreadable image" in r.getMessage() and "broken.jpg" in r.getMessage()
            for r in warnings
        )

        # The readable image is still annotated despite the broken one.
        result = annotation_resolver.get_all_by_collection_name(
            session=db_manager.persistent_session(),
            collection_name="gt",
            parent_collection_id=dataset.collection_id,
        )
        assert len(result.annotations) == 1


@pytest.mark.usefixtures("both_transports")
def test_add_annotations_from_coco__without_embeddings(
    persistent_session: Session, tmp_path: Path
) -> None:
    images_path = tmp_path / "images"
    dataset = _create_dataset_with_image_rows(
        session=persistent_session, image_paths=[images_path / "image1.jpg"]
    )
    annotations_path = tmp_path / "annotations.json"
    annotations_path.write_text(json.dumps(_coco_dict_with(["image1.jpg", "missing.jpg"])))

    dataset.add_annotations_from_coco(
        annotations_json=annotations_path,
        images_root=images_path,
        annotation_source="gt",
        embed_annotations=False,
    )

    result = annotation_resolver.get_all_by_collection_name(
        session=persistent_session, collection_name="gt", parent_collection_id=dataset.collection_id
    )
    assert len(result.annotations) == 1


@pytest.mark.usefixtures("both_transports")
def test_add_annotations_from_yolo__without_embeddings(
    persistent_session: Session, tmp_path: Path
) -> None:
    yaml_path = tmp_path / "data.yaml"
    yaml_path.write_text(yaml.dump({"train": "../train/images", "nc": 1, "names": ["class_0"]}))
    images_path = tmp_path / "train" / "images"
    labels_path = tmp_path / "train" / "labels"
    labels_path.mkdir(parents=True)
    (labels_path / "image1.txt").write_text("0 0.5 0.5 0.4 0.4\n")
    dataset = _create_dataset_with_image_rows(
        session=persistent_session, image_paths=[images_path / "image1.jpg"]
    )

    dataset.add_annotations_from_yolo(
        data_yaml=yaml_path, annotation_source="gt", input_split="train", embed_annotations=False
    )

    result = annotation_resolver.get_all_by_collection_name(
        session=persistent_session, collection_name="gt", parent_collection_id=dataset.collection_id
    )
    assert len(result.annotations) == 1


def test_add_annotations_from_labelformat__mask_confidence(
    patch_collection: None,  # noqa: ARG001
    tmp_path: Path,
) -> None:
    dataset, images_path = _setup_dataset_with_images(tmp_path, ["image1.jpg"])

    add_annotations.add_annotations_from_labelformat(
        root_collection_id=dataset.collection_id,
        input_labels=_MaskInput(filename="image1.jpg", confidence=0.7),
        images_root=images_path,
        collection_name="model_A",
    )

    (sample,) = list(dataset)
    (annotation,) = sample.annotations
    assert isinstance(annotation, SegmentationMaskAnnotation)
    assert annotation.confidence == pytest.approx(0.7)


@pytest.mark.usefixtures("both_transports")
def test_add_annotations_from_pascal_voc_segmentations__without_embeddings(
    persistent_session: Session, tmp_path: Path
) -> None:
    images_path = tmp_path / "images"
    dataset = _create_dataset_with_image_rows(
        session=persistent_session, image_paths=[images_path / "image1.jpg"]
    )
    masks_path = tmp_path / "masks"
    _create_mask(
        mask_path=masks_path / "image1.png",
        mask=np.zeros((IMAGE_SIZE, IMAGE_SIZE), dtype=np.uint8),
    )

    dataset.add_annotations_from_pascal_voc_segmentations(
        masks_path=masks_path,
        images_root=images_path,
        class_id_to_name={0: "bg"},
        annotation_source="gt",
    )

    result = annotation_resolver.get_all_by_collection_name(
        session=persistent_session, collection_name="gt", parent_collection_id=dataset.collection_id
    )
    assert len(result.annotations) == 1


@pytest.mark.usefixtures("both_transports")
def test_add_annotations_from_yolo__with_embeddings(
    persistent_session: Session, tmp_path: Path
) -> None:
    yaml_path = tmp_path / "data.yaml"
    yaml_path.write_text(yaml.dump({"train": "../train/images", "nc": 1, "names": ["class_0"]}))
    images_path = tmp_path / "train" / "images"
    labels_path = tmp_path / "train" / "labels"
    labels_path.mkdir(parents=True)
    (labels_path / "image1.txt").write_text("0 0.5 0.5 0.4 0.4\n")
    dataset = _create_dataset_with_image_rows(
        session=persistent_session, image_paths=[images_path / "image1.jpg"]
    )

    dataset.add_annotations_from_yolo(
        data_yaml=yaml_path, annotation_source="gt", input_split="train"
    )

    result = annotation_resolver.get_all_by_collection_name(
        session=persistent_session, collection_name="gt", parent_collection_id=dataset.collection_id
    )
    (annotation,) = result.annotations
    assert count_sample_embeddings(session=persistent_session, sample_id=annotation.sample_id) == 1


def _create_dataset_with_image_rows(session: Session, image_paths: Sequence[Path]) -> ImageDataset:
    # Adding images from a path does not work over HTTP, so the test writes the image rows.
    _create_sample_images(image_paths=image_paths)
    dataset = ImageDataset.create(name="test_dataset")
    for image_path in image_paths:
        create_image(
            session=session,
            collection_id=dataset.collection_id,
            file_path_abs=str(image_path),
            width=IMAGE_SIZE,
            height=IMAGE_SIZE,
        )
    return dataset
