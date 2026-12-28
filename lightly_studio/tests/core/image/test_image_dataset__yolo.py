from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from random import choice
from typing import Any

import pytest
import yaml
from labelformat.errors import YOLOLabelError
from PIL import Image

from lightly_studio import ImageDataset
from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.core.annotation.polygon import PolygonAnnotation
from lightly_studio.core.annotation_file_task import AnnotationFileTask
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import (
    annotation_collection_coverage_resolver,
    collection_resolver,
)
from tests.helpers_resolvers import count_sample_embeddings


def get_yolo_yaml_dict_valid() -> dict[str, Any]:
    return {
        "train": "../train/images",
        "val": "../val/images",
        "test": "../test/images",
        "nc": 3,
        "names": [
            "class_0",
            "class_1",
            "class_2",
        ],
    }


class TestDataset:
    def test_add_samples_from_yolo_details_valid(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "data.yaml"
        annotations_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        # Create the images
        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        images_path_train.mkdir(parents=True, exist_ok=True)
        labels_path_train.mkdir(parents=True, exist_ok=True)
        _create_sample_images(
            [
                images_path_train / "image1.jpg",
                images_path_train / "image2.jpg",
            ]
        )
        _create_sample_labels(
            [
                labels_path_train / "image1.txt",
                labels_path_train / "image2.txt",
            ]
        )

        # Run the test
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=annotations_path, input_split="train")
        assert dataset.name == "test_dataset"
        samples = list(dataset)

        assert len(samples) == 2
        assert {s.file_name for s in samples} == {"image1.jpg", "image2.jpg"}
        assert all(
            count_sample_embeddings(session=db_manager.persistent_session(), sample_id=s.sample_id)
            == 1
            for s in samples
        )  # Embeddings should be generated

        # Verify first annotation
        annotation = samples[0].annotations[0]
        assert isinstance(annotation, ObjectDetectionAnnotation)
        assert annotation.height == 4
        assert annotation.width == 4
        assert annotation.x == 3
        assert annotation.y == 3
        assert annotation.class_name in ("class_0", "class_1", "class_2")

        # Verify second annotation
        annotation = samples[1].annotations[0]
        assert isinstance(annotation, ObjectDetectionAnnotation)
        assert annotation.height == 4
        assert annotation.width == 4
        assert annotation.x == 3
        assert annotation.y == 3
        assert annotation.class_name in ("class_0", "class_1", "class_2")

    def test_add_samples_from_yolo__valid(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        _create_images(images_path_train)
        _create_labels(labels_path_train)

        images_path_val = tmp_path / "val" / "images"
        labels_path_val = tmp_path / "val" / "labels"
        _create_images(images_path_val)
        _create_labels(labels_path_val)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")
        assert len(list(dataset)) == 2

    def test_add_samples_from_yolo__valid_test_split(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        _create_images(images_path_train)
        _create_labels(labels_path_train)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="test")
        assert len(list(dataset)) == 0

    def test_add_samples_from_yolo__tags_created_for_split(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        _create_images(images_path_train)
        _create_labels(labels_path_train)

        images_path_val = tmp_path / "val" / "images"
        labels_path_val = tmp_path / "val" / "labels"
        _create_images(images_path_val)
        _create_labels(labels_path_val)

        dataset = ImageDataset.create()
        dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")

        samples = list(dataset)
        assert len(samples) == 2
        assert all("train" in sample.tags for sample in samples)

    def test_add_samples_from_yolo__tags_created_for_tag_depth(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path = tmp_path / "train" / "images"
        labels_path = tmp_path / "train" / "labels"
        _create_sample_images(
            [
                images_path / "dogs" / "husky" / "image1.jpg",
                images_path / "cats" / "image2.jpg",
                images_path / "image3.jpg",
            ]
        )
        _create_sample_labels(
            [
                labels_path / "dogs" / "husky" / "image1.txt",
                labels_path / "cats" / "image2.txt",
                labels_path / "image3.txt",
            ]
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(
            data_yaml=yaml_path, input_split="train", tag_depth=2, embed=False
        )

        samples = list(dataset)
        assert len(samples) == 3
        name_to_tags = {Path(s.file_name).name: s.tags for s in samples}
        # Directory tags are added on top of the "train" split tag.
        assert name_to_tags["image1.jpg"] == {"train", "dogs", "husky"}
        assert name_to_tags["image2.jpg"] == {"train", "cats"}
        assert name_to_tags["image3.jpg"] == {"train"}

    @pytest.mark.parametrize("tag_depth", [-1, -5])
    def test_add_samples_from_yolo__invalid_tag_depth(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        tag_depth: int,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match="tag_depth must be non-negative"):
            dataset.add_samples_from_yolo(
                data_yaml=yaml_path, input_split="train", tag_depth=tag_depth
            )

    def test_add_samples_from_yolo__all_splits_loaded(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        # Create train split
        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        _create_images(images_path_train)
        _create_labels(labels_path_train)

        # Create val split
        images_path_val = tmp_path / "val" / "images"
        labels_path_val = tmp_path / "val" / "labels"
        _create_images(images_path_val)
        _create_labels(labels_path_val)

        dataset = ImageDataset.create()
        # Load all splits (default behavior when input_split=None)
        dataset.add_samples_from_yolo(data_yaml=yaml_path)

        samples = list(dataset)
        assert len(samples) == 4
        assert samples[0].tags == {"train"}
        assert samples[1].tags == {"train"}
        assert samples[2].tags == {"val"}
        assert samples[3].tags == {"val"}

    def test_add_samples_from_yolo__limit_across_splits(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        """``limit`` caps the total number of samples across all processed splits."""
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        # Two images per split (train + val) => 4 available in total.
        _create_images(tmp_path / "train" / "images")
        _create_labels(tmp_path / "train" / "labels")
        _create_images(tmp_path / "val" / "images")
        _create_labels(tmp_path / "val" / "labels")

        dataset = ImageDataset.create(name="test_dataset")
        # limit=3 should load both train images, then only one val image.
        dataset.add_samples_from_yolo(data_yaml=yaml_path, limit=3)
        assert len(list(dataset)) == 3

        # A second run counts the images that are already in the dataset.
        dataset.add_samples_from_yolo(data_yaml=yaml_path, limit=3)
        assert len(list(dataset)) == 3

    @pytest.mark.usefixtures("patch_collection")
    def test_add_samples_from_yolo__limit_ignores_later_malformed_label(
        self, tmp_path: Path
    ) -> None:
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line="0 0.5 0.5 0.4 0.4",
            label_names=["image1", "image2"],
        )
        (tmp_path / "train" / "labels" / "image2.txt").write_text("7 0.5 0.5 0.4 0.4\n")

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=data_yaml, input_split="train", limit=1)

        (sample,) = list(dataset)
        assert sample.file_name == "image1.jpg"
        assert len(sample.annotations) == 1
        assert sample.tags == {"train"}

    @pytest.mark.usefixtures("patch_collection")
    def test_add_samples_from_yolo__new_image_after_annotated_image(self, tmp_path: Path) -> None:
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line="0 0.5 0.5 0.4 0.4",
            label_names=["image1", "image2"],
        )
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=data_yaml, input_split="train", limit=1)

        dataset.add_samples_from_yolo(data_yaml=data_yaml, input_split="train")

        annotation_counts = {sample.file_name: len(sample.annotations) for sample in dataset}
        assert annotation_counts == {"image1.jpg": 1, "image2.jpg": 1}

    @pytest.mark.parametrize("limit", [0, -1])
    def test_add_samples_from_yolo__invalid_limit(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        limit: int,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match=r"limit must be greater than 0"):
            dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train", limit=limit)

    # TODO(Jonas 9/25): We might want a warning here --> since folder does not exist
    def test_add_samples_from_yolo__labels_folder_non_exist(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path_train = tmp_path / "train" / "images"
        _create_images(images_path_train)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")
        assert len(list(dataset)) == 0

    # TODO(Jonas 9/25): We might want a warning here --> since label files don't match images
    def test_add_samples_from_yolo__labels_not_match_images(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        _create_images(images_path_train)  # creates image1.jpg and image2.jpg
        _create_labels(labels_path_train, label_file_names=["image1", "image4"])

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")
        assert len(list(dataset)) == 1

    def test_add_samples_from_yolo__anno_not_match_cat(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        _create_images(images_path_train)
        _create_labels(labels_path_train, class_sample_pool=[3, 4])

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(YOLOLabelError, match="unknown class ID"):
            dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")

    # TODO(Jonas 9/25): We might want a warning here --> since no dir exists
    def test_add_samples_from_yolo__train_path_invalid(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yolo_yaml_dict_path_broken = get_yolo_yaml_dict_valid()
        yolo_yaml_dict_path_broken["train"] = "../invalid_path/images"

        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(yolo_yaml_dict_path_broken))

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")
        assert len(list(dataset)) == 0

    def test_add_samples_from_yolo__categories_missing_yaml(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yolo_yaml_dict_categories_missing = get_yolo_yaml_dict_valid()
        yolo_yaml_dict_categories_missing.pop("names")
        yolo_yaml_dict_categories_missing.pop("nc")

        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(yolo_yaml_dict_categories_missing))

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(KeyError):
            dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")

    def test_add_samples_from_yolo__yaml_corrupt(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text("corrupted yaml content")

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            ValueError, match=f"Split 'train' not found in config file '{yaml_path}'"
        ):
            dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")

    def test_add_samples_from_yolo__unknown_split(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            ValueError, match=f"Split 'training' not found in config file '{yaml_path}'"
        ):
            dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="training")

    def test_add_samples_from_yolo__splits_missing_yaml(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"
        yaml_path.write_text(yaml.dump({"nc": 1, "names": ["class_0"]}))

        dataset = ImageDataset.create()
        with pytest.raises(ValueError, match=f"No splits found in config file '{yaml_path}'"):
            dataset.add_samples_from_yolo(data_yaml=yaml_path)

    def test_add_samples_from_yolo__yaml_not_a_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.yaml"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            FileNotFoundError, match=f"YOLO data yaml file not found: '{yaml_path}'"
        ):
            dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")

    def test_add_samples_from_yolo__yaml_wrong_suffix(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        yaml_path = tmp_path / "data.invalid_suffix"
        yaml_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            FileNotFoundError, match=f"YOLO data yaml file not found: '{yaml_path}'"
        ):
            dataset.add_samples_from_yolo(data_yaml=yaml_path, input_split="train")

    def test_add_samples_from_yolo__dont_embed(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "data.yaml"
        annotations_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        # Create the images
        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        images_path_train.mkdir(parents=True, exist_ok=True)
        labels_path_train.mkdir(parents=True, exist_ok=True)
        _create_sample_images([images_path_train / "image1.jpg"])
        _create_sample_labels([labels_path_train / "image1.txt"])

        # Run the test
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=annotations_path, input_split="train", embed=False)

        # No embedding should be created
        samples = list(dataset)
        assert len(samples) == 1
        assert (
            count_sample_embeddings(
                session=db_manager.persistent_session(), sample_id=samples[0].sample_id
            )
            == 0
        )

    def test_add_samples_from_yolo__records_broken_image(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        # YOLO opens every image to read its dimensions during the get_images()/get_labels()
        # folder scans, so a broken image must be recorded as BROKEN and skipped instead of
        # aborting the ingest.
        annotations_path = tmp_path / "data.yaml"
        annotations_path.write_text(yaml.dump(get_yolo_yaml_dict_valid()))

        images_path_train = tmp_path / "train" / "images"
        labels_path_train = tmp_path / "train" / "labels"
        _create_sample_images([images_path_train / "good.jpg"])
        _create_sample_labels([labels_path_train / "good.txt"])

        # A broken image: present on disk but not decodable, with a matching label file.
        (images_path_train / "broken.jpg").write_bytes(b"not a real image")
        _create_sample_labels([labels_path_train / "broken.txt"])

        dataset = ImageDataset.create(name="test_dataset")
        with caplog.at_level("INFO", logger="lightly_studio.core.file_outcome_report"):
            dataset.add_samples_from_yolo(
                data_yaml=annotations_path, input_split="train", embed=False
            )

        # Only the readable image becomes a sample; the broken one is skipped, not created.
        samples = list(dataset)
        assert [sample.file_name for sample in samples] == ["good.jpg"]

        # The broken image is recorded in the end-of-run summary.
        assert "added=1" in caplog.text
        assert "broken=1" in caplog.text

    @pytest.mark.parametrize(
        ("image_state", "annotation_state", "probe_added", "probe_annotations", "broken_count"),
        [
            # A decodable image with a valid label: added and annotated.
            ("healthy", "healthy", True, 1, 0),
            # A decodable image with no label file: get_labels() skips it, so it is never
            # offered for sample creation and no sample is added.
            ("healthy", "missing", False, 0, 0),
            # An undecodable image: recorded BROKEN and skipped during the folder scan,
            # regardless of its label state.
            ("broken", "healthy", False, 0, 1),
            ("broken", "broken", False, 0, 1),
            ("broken", "missing", False, 0, 1),
            # An image absent from the folder: never discovered by the scan, so its label (if
            # any) is a solitary label that YOLO ignores. Nothing is added or recorded.
            ("missing", "healthy", False, 0, 0),
            ("missing", "broken", False, 0, 0),
            ("missing", "missing", False, 0, 0),
        ],
    )
    def test_add_samples_from_yolo__image_x_annotation_matrix(  # noqa: PLR0913
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
        image_state: str,
        annotation_state: str,
        probe_added: bool,
        probe_annotations: int,
        broken_count: int,
    ) -> None:
        # End-to-end coverage of a healthy/broken/missing image with a healthy/broken/missing
        # annotation. A healthy image with a broken annotation raises an error, so other tests
        # cover it. A guaranteed-healthy "anchor" pair is always present so the run never fails
        # with AllInputFilesFailedError and each probe outcome is asserted in isolation.
        annotations_path = tmp_path / "data.yaml"
        annotations_path.write_text(
            yaml.dump({"train": "../train/images", "nc": 1, "names": ["c"]})
        )

        images_path = tmp_path / "train" / "images"
        labels_path = tmp_path / "train" / "labels"
        images_path.mkdir(parents=True, exist_ok=True)
        labels_path.mkdir(parents=True, exist_ok=True)

        # Anchor: a decodable image with a single valid box.
        Image.new("RGB", (10, 10)).save(images_path / "anchor.jpg")
        (labels_path / "anchor.txt").write_text("0 0.5 0.5 0.4 0.4\n")

        # Probe image.
        if image_state == "healthy":
            Image.new("RGB", (10, 10)).save(images_path / "probe.jpg")
        elif image_state == "broken":
            (images_path / "probe.jpg").write_bytes(b"not a real image")
        # "missing": no probe image file is created.

        # Probe annotation.
        if annotation_state == "healthy":
            (labels_path / "probe.txt").write_text("0 0.5 0.5 0.4 0.4\n")
        elif annotation_state == "broken":
            # The label is never read, because the probe image is broken or missing.
            (labels_path / "probe.txt").write_text("not a valid yolo label line\n")
        # "missing": no probe label file is created.

        dataset = ImageDataset.create(name="test_dataset")
        with caplog.at_level("INFO", logger="lightly_studio.core.file_outcome_report"):
            dataset.add_samples_from_yolo(
                data_yaml=annotations_path, input_split="train", embed=False
            )

        samples = list(dataset)
        names = {sample.file_name for sample in samples}

        # The anchor is always added; the probe is added only in the expected combinations.
        assert "anchor.jpg" in names
        assert ("probe.jpg" in names) == probe_added

        # The anchor contributes one annotation; the probe adds its expected count on top.
        total_annotations = sum(len(sample.annotations) for sample in samples)
        assert total_annotations == 1 + probe_annotations

        # A broken probe image is recorded BROKEN exactly once; other states record none.
        assert f"broken={broken_count}" in caplog.text

    def test_add_samples_from_yolo__coverage_includes_empty_label_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        """Coverage must include images with empty label files (zero-detection case)."""
        (tmp_path / "data.yaml").write_text(yaml.dump(get_yolo_yaml_dict_valid()))
        images_path = tmp_path / "train" / "images"
        labels_path = tmp_path / "train" / "labels"
        images_path.mkdir(parents=True, exist_ok=True)
        labels_path.mkdir(parents=True, exist_ok=True)
        _create_sample_images([images_path / "image1.jpg", images_path / "image2.jpg"])
        _create_sample_labels([labels_path / "image1.txt"])
        (labels_path / "image2.txt").write_text("")

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(
            data_yaml=tmp_path / "data.yaml", input_split="train", embed=False
        )

        samples = list(dataset)
        # Verify both images were loaded (including empty-label image2).
        assert len(samples) == 2, f"Expected 2 samples, got {len(samples)}"
        image1_sample = next((s for s in samples if "image1" in s.file_path_abs), None)
        image2_sample = next((s for s in samples if "image2" in s.file_path_abs), None)
        assert image1_sample is not None, "image1 must be loaded"
        assert image2_sample is not None, "image2 (empty label) must be loaded"
        assert len(image2_sample.annotations) == 0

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
        assert covered == {image1_sample.sample_id, image2_sample.sample_id}

    @pytest.mark.parametrize(
        ("label_line", "expected_confidence"),
        [
            ("0 0.5 0.5 0.4 0.4 0.9", 0.9),
            ("0 0.5 0.5 0.4 0.4", None),
        ],
    )
    def test_add_samples_from_yolo__box_confidence(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        label_line: str,
        expected_confidence: float | None,
    ) -> None:
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line=label_line,
            label_names=["image1"],
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(data_yaml=data_yaml, input_split="train")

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
    def test_add_samples_from_yolo__malformed_line(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        annotation_task: AnnotationFileTask,
        malformed_line: str,
    ) -> None:
        # Line 1 is blank.
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line=f"\n{malformed_line}",
            label_names=["image1"],
        )
        label_path = tmp_path / "train" / "labels" / "image1.txt"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(YOLOLabelError, match=re.escape(f"{label_path}, line 2")):
            dataset.add_samples_from_yolo(
                data_yaml=data_yaml, input_split="train", annotation_task=annotation_task
            )

        assert len(list(dataset)) == 0

    def test_add_samples_from_yolo__instance_segmentation(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line="0 0.1 0.1 0.5 0.1 0.5 0.5",
            label_names=["image1"],
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(
            data_yaml=data_yaml,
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
    def test_add_samples_from_yolo__polygon_confidence(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        label_line: str,
        expected_confidence: float | None,
    ) -> None:
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line=label_line,
            label_names=["image1"],
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(
            data_yaml=data_yaml,
            input_split="train",
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        (sample,) = list(dataset)
        (annotation,) = sample.annotations
        assert isinstance(annotation, PolygonAnnotation)
        assert annotation.polygons == [[(10.0, 5.0), (50.0, 5.0), (50.0, 25.0)]]
        assert annotation.confidence == pytest.approx(expected_confidence)

    def test_add_samples_from_yolo__instance_segmentation_blank_line(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line="\n0 0.1 0.1 0.5 0.1 0.5 0.5",
            label_names=["image1"],
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(
            data_yaml=data_yaml,
            input_split="train",
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        (sample,) = list(dataset)
        (annotation,) = sample.annotations
        assert isinstance(annotation, PolygonAnnotation)
        assert annotation.polygons == [[(10.0, 5.0), (50.0, 5.0), (50.0, 25.0)]]

    def test_add_samples_from_yolo__instance_segmentation_missing_label_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        # image2.jpg has no label file.
        data_yaml = _write_yolo_dataset(
            tmp_path=tmp_path,
            image_size=(100, 50),
            label_line="0 0.1 0.1 0.5 0.1 0.5 0.5",
            label_names=["image1"],
            image_names=["image1", "image2"],
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_yolo(
            data_yaml=data_yaml,
            input_split="train",
            annotation_task=AnnotationFileTask.INSTANCE_SEGMENTATION,
        )

        assert [s.file_name for s in dataset] == ["image1.jpg"]


def _create_sample_images(image_paths: list[Path]) -> None:
    for image_path in image_paths:
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10)).save(image_path)


def _create_sample_labels(
    label_paths: list[Path], class_sample_pool: list[int] | None = None
) -> None:
    if class_sample_pool is None:
        class_sample_pool = [0, 1, 2]
    for label_path in label_paths:
        label_path.parent.mkdir(parents=True, exist_ok=True)
        label_path.write_text(f"{choice(class_sample_pool)} 0.5 0.5 0.4 0.4\n")


def _create_images(images_path_train: Path) -> None:
    images_path_train.mkdir(parents=True, exist_ok=True)
    _create_sample_images(
        [
            images_path_train / "image1.jpg",
            images_path_train / "image2.jpg",
        ]
    )


def _create_labels(
    labels_path_train: Path,
    label_file_names: list[str] | None = None,
    class_sample_pool: list[int] | None = None,
) -> None:
    if label_file_names is None:
        label_file_names = ["image1", "image2"]
    if class_sample_pool is None:
        class_sample_pool = [0, 1, 2]
    labels_path_train.mkdir(parents=True, exist_ok=True)
    _create_sample_labels(
        [labels_path_train / f"{name}.txt" for name in label_file_names],
        class_sample_pool=class_sample_pool,
    )


def _write_yolo_dataset(
    tmp_path: Path,
    image_size: tuple[int, int],
    label_line: str,
    label_names: Sequence[str],
    image_names: Sequence[str] | None = None,
) -> Path:
    data_yaml = tmp_path / "data.yaml"
    data_yaml.write_text(yaml.dump({"train": "../train/images", "nc": 1, "names": ["class_0"]}))
    images_path = tmp_path / "train" / "images"
    labels_path = tmp_path / "train" / "labels"
    images_path.mkdir(parents=True)
    labels_path.mkdir(parents=True)
    for name in image_names or label_names:
        Image.new("RGB", image_size).save(images_path / f"{name}.jpg")
    for name in label_names:
        (labels_path / f"{name}.txt").write_text(f"{label_line}\n")
    return data_yaml
