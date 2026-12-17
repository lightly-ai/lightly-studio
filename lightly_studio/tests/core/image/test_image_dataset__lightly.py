from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from lightly_studio import ImageDataset
from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.database import db_manager
from tests.helpers_resolvers import count_sample_embeddings


class TestDataset:
    def test_add_samples_from_lightly(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        # Create the images
        images_path = tmp_path / "images"
        preds_path = tmp_path / "predictions"
        images_path.mkdir(parents=True, exist_ok=True)
        preds_path.mkdir(parents=True, exist_ok=True)
        _create_sample_images(
            image_paths=[
                images_path / "image1.jpg",
                images_path / "image2.jpg",
            ]
        )

        pred1_path = preds_path / "image1.json"
        pred1_path.write_text(json.dumps(_get_lightly_annotation_dict_1()))

        pred2_path = preds_path / "image2.json"
        pred2_path.write_text(json.dumps(_get_lightly_annotation_dict_2()))

        schema_path = preds_path / "schema.json"
        schema_path.write_text(json.dumps(_get_lightly_schema_dict()))

        # Run the test
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_lightly(input_folder=preds_path)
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
        assert pytest.approx(annotation.confidence) == 0.75

        # Verify the second sample and its annotations
        annotations_by_class_name = {
            annotation.class_name: annotation for annotation in samples[1].annotations
        }
        assert annotations_by_class_name.keys() == {"cat", "dog"}

        annotation = annotations_by_class_name["cat"]
        assert isinstance(annotation, ObjectDetectionAnnotation)
        assert annotation.height == 100
        assert annotation.width == 100
        assert annotation.x == 200
        assert annotation.y == 200
        assert pytest.approx(annotation.confidence) == 0.57

        annotation = annotations_by_class_name["dog"]
        assert isinstance(annotation, ObjectDetectionAnnotation)
        assert annotation.height == 10
        assert annotation.width == 10
        assert annotation.x == 20
        assert annotation.y == 20
        assert pytest.approx(annotation.confidence) == 0.99

    def test_add_samples_from_lightly__limit(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "images"
        preds_path = tmp_path / "predictions"
        _create_sample_images(
            image_paths=[
                images_path / "image1.jpg",
                images_path / "image2.jpg",
            ]
        )
        preds_path.mkdir(parents=True, exist_ok=True)
        (preds_path / "image1.json").write_text(json.dumps(_get_lightly_annotation_dict_1()))
        (preds_path / "image2.json").write_text(json.dumps(_get_lightly_annotation_dict_2()))
        (preds_path / "schema.json").write_text(json.dumps(_get_lightly_schema_dict()))

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_lightly(input_folder=preds_path, limit=1)

        assert len(list(dataset)) == 1


def _create_sample_images(image_paths: list[Path]) -> None:
    for image_path in image_paths:
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10)).save(image_path)


def _get_lightly_annotation_dict_1() -> dict[str, Any]:
    return {
        "file_name": "image1.jpg",
        "predictions": [
            {"category_id": 1, "bbox": [100, 100, 200, 200], "score": 0.75},
        ],
    }


def _get_lightly_annotation_dict_2() -> dict[str, Any]:
    return {
        "file_name": "image2.jpg",
        "predictions": [
            {"category_id": 1, "bbox": [200, 200, 100, 100], "score": 0.57},
            {"category_id": 2, "bbox": [20, 20, 10, 10], "score": 0.99},
        ],
    }


def _get_lightly_schema_dict() -> dict[str, Any]:
    return {
        "task_type": "object-detection",
        "categories": [
            {"id": 1, "name": "cat"},
            {"id": 2, "name": "dog"},
        ],
    }
