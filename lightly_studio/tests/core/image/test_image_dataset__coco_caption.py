from __future__ import annotations

import json
import uuid
from pathlib import Path

import fsspec
import pytest
from PIL import Image
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.core.image import add_images
from lightly_studio.type_definitions import PathLike
from tests.helpers_resolvers import count_sample_embeddings


class TestDataset:
    @pytest.mark.usefixtures("both_transports")
    def test_add_samples_from_coco_caption__details_valid(
        self,
        persistent_session: Session,
        tmp_path: Path,
    ) -> None:
        # Create and save the coco json file containing the captions
        annotations_path = tmp_path / "annotations.json"
        _get_captions_input(annotations_path=annotations_path)

        # Create images
        images_path = _create_valid_samples(tmp_path)

        # Run the test
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco_caption(
            annotations_json=annotations_path,
            images_path=images_path,
        )
        assert dataset.name == "test_dataset"
        samples = list(dataset)

        assert len(samples) == 2
        assert {s.file_name for s in samples} == {"image1.jpg", "image2.jpg"}
        assert all(
            count_sample_embeddings(session=persistent_session, sample_id=s.sample_id) == 1
            for s in samples
        )  # Embeddings should be generated

        # Assert captions
        captions_map = {s.file_name: sorted(s.captions) for s in samples}

        assert captions_map == {
            "image1.jpg": ["Caption 1 of image 1", "Caption 2 of image 1"],
            "image2.jpg": ["Caption 1 of image 2"],
        }

    def test_add_samples_from_coco_caption__corrupted_json(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        annotations_path.write_text("{ this is not valid json }")
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(json.JSONDecodeError):
            dataset.add_samples_from_coco_caption(
                annotations_json=annotations_path,
                images_path=images_path,
            )

    def test_add_samples_from_coco_caption__annotations_json_no_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        images_path = tmp_path / "images"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            FileNotFoundError, match=f"COCO caption json file not found: '{annotations_path}'"
        ):
            dataset.add_samples_from_coco_caption(
                annotations_json=annotations_path,
                images_path=images_path,
            )

    def test_add_samples_from_coco_caption__annotations_json_wrong_suffix(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.invalid_suffix"
        _get_captions_input(annotations_path=annotations_path)

        images_path = tmp_path / "images"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(
            FileNotFoundError, match=f"COCO caption json file not found: '{annotations_path}'"
        ):
            dataset.add_samples_from_coco_caption(
                annotations_json=annotations_path,
                images_path=images_path,
            )

    @pytest.mark.usefixtures("both_transports")
    def test_add_samples_from_coco_caption__limit(
        self,
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        _get_captions_input(annotations_path=annotations_path)
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco_caption(
            annotations_json=annotations_path,
            images_path=images_path,
            limit=1,
        )

        samples = list(dataset)
        assert len(samples) == 1
        assert samples[0].file_name == "image1.jpg"

    @pytest.mark.usefixtures("both_transports")
    def test_add_samples_from_coco_caption__adds_missing_captions_after_interrupted_run(
        self,
        mocker: MockerFixture,
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        _get_captions_input(annotations_path=annotations_path)
        images_path = _create_valid_samples(path=tmp_path)
        dataset = ImageDataset.create(name="test_dataset")
        mocker.patch.object(add_images, "COCO_CAPTION_BATCH_SIZE", 1)
        # The first batch gets no captions and the second batch stops the run.
        failing_captions = mocker.patch.object(
            add_images, "_process_batch_captions", side_effect=[None, RuntimeError]
        )
        with pytest.raises(RuntimeError):
            dataset.add_samples_from_coco_caption(
                annotations_json=annotations_path,
                images_path=images_path,
                split="train",
                embed=False,
            )
        mocker.stop(failing_captions)

        for _ in range(2):
            dataset.add_samples_from_coco_caption(
                annotations_json=annotations_path,
                images_path=images_path,
                split="train",
                embed=False,
            )

        assert [s.tags for s in dataset] == [{"train"}, {"train"}]
        captions_map = {s.file_name: sorted(s.captions) for s in dataset}
        assert captions_map == {
            "image1.jpg": ["Caption 1 of image 1", "Caption 2 of image 1"],
            "image2.jpg": ["Caption 1 of image 2"],
        }

    @pytest.mark.parametrize("limit", [0, -1])
    def test_add_samples_from_coco_caption__invalid_limit(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        limit: int,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        _get_captions_input(annotations_path=annotations_path)
        images_path = _create_valid_samples(tmp_path)

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match=r"limit must be greater than 0"):
            dataset.add_samples_from_coco_caption(
                annotations_json=annotations_path,
                images_path=images_path,
                limit=limit,
            )

    @pytest.mark.usefixtures("both_transports")
    def test_add_samples_from_coco_caption__dont_embed(
        self,
        persistent_session: Session,
        tmp_path: Path,
    ) -> None:
        annotations_path = tmp_path / "annotations.json"
        _get_captions_input(annotations_path=annotations_path)
        images_path = _create_valid_samples(tmp_path)

        # Run the test
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco_caption(
            annotations_json=annotations_path,
            images_path=images_path,
            embed=False,
        )

        # Check that an embedding was not created
        samples = list(dataset)
        assert all(
            count_sample_embeddings(session=persistent_session, sample_id=sample.sample_id) == 0
            for sample in samples
        )

    @pytest.mark.usefixtures("patch_collection")
    def test_add_samples_from_coco_caption__cloud_paths(self) -> None:
        root = f"memory://coco_caption_{uuid.uuid4().hex}"
        _get_captions_input(annotations_path=f"{root}/annotations.json")
        for file_name in ["image1.jpg", "image2.jpg"]:
            with fsspec.open(f"{root}/images/{file_name}", "wb") as file:
                Image.new("RGB", (10, 10)).save(file, format="JPEG")

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_coco_caption(
            annotations_json=f"{root}/annotations.json",
            images_path=f"{root}/images",
            embed=False,
        )

        file_paths = sorted(sample.file_path_abs for sample in dataset)
        assert file_paths == [f"{root}/images/image1.jpg", f"{root}/images/image2.jpg"]
        captions = sorted(caption for sample in dataset for caption in sample.captions)
        assert captions == ["Caption 1 of image 1", "Caption 1 of image 2", "Caption 2 of image 1"]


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


def _get_captions_input(annotations_path: PathLike) -> None:
    """Creates a coco caption json and saves it for testing.

    Args:
        annotations_path: The path of the annotation json file.
    """
    coco_caption_dict = {
        "images": [
            {"id": 1, "file_name": "image1.jpg", "width": 640, "height": 480},
            {"id": 2, "file_name": "image2.jpg", "width": 640, "height": 480},
        ],
        "annotations": [
            {
                "id": 1,
                "image_id": 1,
                "caption": "Caption 1 of image 1",
            },
            {
                "id": 2,
                "image_id": 1,
                "caption": "Caption 2 of image 1",
            },
            {
                "id": 3,
                "image_id": 2,
                "caption": "Caption 1 of image 2",
            },
        ],
    }
    with fsspec.open(str(annotations_path), "w") as file:
        file.write(json.dumps(coco_caption_dict))
