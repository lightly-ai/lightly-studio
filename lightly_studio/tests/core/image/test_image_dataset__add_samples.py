from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from labelformat.formats import COCOObjectDetectionInput
from PIL import Image
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.core.image import add_annotations
from lightly_studio.resolvers import collection_resolver
from tests.helpers_resolvers import count_sample_embeddings

IMAGE_SIZE = 10


def _add_samples_from_labelformat(dataset: ImageDataset, tmp_path: Path, **options: Any) -> None:
    dataset.add_samples_from_labelformat(
        input_labels=COCOObjectDetectionInput(
            input_file=_write_coco_annotations(tmp_path=tmp_path)
        ),
        images_path=tmp_path / "images",
        split="train",
        annotation_source="gt",
        **options,
    )


def _add_samples_from_yolo(dataset: ImageDataset, tmp_path: Path, **options: Any) -> None:
    yaml_path = tmp_path / "data.yaml"
    yaml_path.write_text(yaml.dump({"train": "images", "nc": 1, "names": ["cat"]}))
    labels_path = tmp_path / "labels"
    labels_path.mkdir(exist_ok=True)
    (labels_path / "image1.txt").write_text("0 0.5 0.5 0.4 0.4\n")
    dataset.add_samples_from_yolo(
        data_yaml=yaml_path,
        input_split="train",
        annotation_source="gt",
        **options,
    )


def _add_samples_from_coco(dataset: ImageDataset, tmp_path: Path, **options: Any) -> None:
    dataset.add_samples_from_coco(
        annotations_json=_write_coco_annotations(tmp_path=tmp_path),
        images_path=tmp_path / "images",
        split="train",
        annotation_source="gt",
        **options,
    )


def _add_samples_from_lightly(dataset: ImageDataset, tmp_path: Path, **options: Any) -> None:
    input_folder = tmp_path / "predictions"
    input_folder.mkdir(exist_ok=True)
    (input_folder / "schema.json").write_text(
        json.dumps({"task_type": "object-detection", "categories": [{"id": 0, "name": "cat"}]})
    )
    (input_folder / "image1.json").write_text(
        json.dumps(
            {
                "file_name": "image1.jpg",
                "predictions": [{"category_id": 0, "bbox": [3, 3, 4, 4], "score": 0.5}],
            }
        )
    )
    dataset.add_samples_from_lightly(
        input_folder=input_folder,
        split="train",
        annotation_source="gt",
        **options,
    )


ADD_SAMPLES_FUNCTIONS = [
    _add_samples_from_labelformat,
    _add_samples_from_yolo,
    _add_samples_from_coco,
    _add_samples_from_lightly,
]


@pytest.mark.usefixtures("both_transports")
@pytest.mark.parametrize("add_samples", ADD_SAMPLES_FUNCTIONS)
def test_add_samples__without_annotation_embeddings(
    persistent_session: Session, add_samples: Callable[..., None], tmp_path: Path
) -> None:
    _create_image(tmp_path=tmp_path)
    dataset = ImageDataset.create(name="test_dataset")

    add_samples(dataset=dataset, tmp_path=tmp_path, embed_annotations=False)

    (sample,) = list(dataset)
    assert sample.file_name == "image1.jpg"
    assert sample.tags == {"train"}
    assert count_sample_embeddings(session=persistent_session, sample_id=sample.sample_id) == 1
    (annotation,) = sample.annotations
    assert annotation.class_name == "cat"
    assert annotation.annotation_source == "gt"
    assert (
        count_sample_embeddings(session=persistent_session, sample_id=annotation.annotation_id) == 0
    )


@pytest.mark.usefixtures("both_transports")
@pytest.mark.parametrize("add_samples", ADD_SAMPLES_FUNCTIONS)
def test_add_samples__adds_missing_annotations_and_tag_after_interrupted_run(
    mocker: MockerFixture, add_samples: Callable[..., None], tmp_path: Path
) -> None:
    _create_image(tmp_path=tmp_path)
    dataset = ImageDataset.create(name="test_dataset")
    failing_annotations = mocker.patch.object(
        add_annotations, "add_annotations_from_labelformat", side_effect=RuntimeError
    )
    with pytest.raises(RuntimeError):
        add_samples(dataset=dataset, tmp_path=tmp_path, embed_annotations=False)
    mocker.stop(failing_annotations)

    add_samples(dataset=dataset, tmp_path=tmp_path, embed_annotations=False)

    (sample,) = list(dataset)
    assert sample.tags == {"train"}
    (annotation,) = sample.annotations
    assert annotation.class_name == "cat"
    assert annotation.annotation_source == "gt"


@pytest.mark.usefixtures("both_transports")
@pytest.mark.parametrize("add_samples", ADD_SAMPLES_FUNCTIONS)
def test_add_samples__second_run_adds_no_annotations(
    add_samples: Callable[..., None], tmp_path: Path
) -> None:
    _create_image(tmp_path=tmp_path)
    dataset = ImageDataset.create(name="test_dataset")

    add_samples(dataset=dataset, tmp_path=tmp_path, embed_annotations=False)
    add_samples(dataset=dataset, tmp_path=tmp_path, embed_annotations=False)

    (sample,) = list(dataset)
    (annotation,) = sample.annotations
    assert annotation.class_name == "cat"


@pytest.mark.parametrize("connect_transport", ["remote"], indirect=True)
@pytest.mark.parametrize("add_samples", ADD_SAMPLES_FUNCTIONS)
def test_add_samples__remote_annotation_embeddings(
    persistent_session: Session,
    connect_transport: Callable[[], None],
    add_samples: Callable[..., None],
    tmp_path: Path,
) -> None:
    _create_image(tmp_path=tmp_path)
    dataset = ImageDataset.create(name="test_dataset")
    connect_transport()

    with pytest.raises(NotImplementedError, match="Pass embed_annotations=False"):
        add_samples(dataset=dataset, tmp_path=tmp_path)

    assert list(dataset) == []
    source = collection_resolver.get_by_name(
        session=persistent_session, name="gt", parent_collection_id=dataset.collection_id
    )
    assert source is None


def _create_image(tmp_path: Path) -> None:
    images_path = tmp_path / "images"
    images_path.mkdir()
    Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE)).save(images_path / "image1.jpg")


def _write_coco_annotations(tmp_path: Path) -> Path:
    annotations_path = tmp_path / "annotations.json"
    annotations_path.write_text(
        json.dumps(
            {
                "images": [
                    {
                        "id": 1,
                        "file_name": "image1.jpg",
                        "width": IMAGE_SIZE,
                        "height": IMAGE_SIZE,
                    }
                ],
                "annotations": [{"id": 1, "image_id": 1, "category_id": 1, "bbox": [3, 3, 4, 4]}],
                "categories": [{"id": 1, "name": "cat"}],
            }
        )
    )
    return annotations_path
