from __future__ import annotations

import logging
from pathlib import Path

import pytest
from PIL import Image
from pytest_mock import MockerFixture as Mocker
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.core.file_outcome_report import AllInputFilesFailedError
from lightly_studio.core.image import add_images
from lightly_studio.embed import embedder_registry
from lightly_studio.embed.embedder_registry import EmbedderRegistry
from lightly_studio.embed.random_embedder import RandomEmbedder
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import count_sample_embeddings


class TestDataset:
    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__valid(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "my_dataset"
        images_path.mkdir()
        _create_sample_images(
            [
                images_path / "image1.jpg",
                images_path / "image2.png",
                images_path / "image3.BMP",
                images_path / "image4.tif",
                images_path / "image5.TIFF",
                images_path / "subfolder" / "image6.jpg",
            ]
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path)

        samples = dataset.query().to_list()
        assert len(samples) == 6
        assert {s.file_name for s in samples} == {
            "image1.jpg",
            "image2.png",
            "image3.BMP",
            "image4.tif",
            "image5.TIFF",
            "image6.jpg",
        }
        # Check that embeddings were created
        assert all(
            count_sample_embeddings(session=db_session, sample_id=sample.sample_id) == 1
            for sample in samples
        )

    def test_dataset_add_images_from_path__relative_path(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        mocker: Mocker,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        transport = mocker.Mock()
        mocker.patch.object(active_transport._active, "transport", transport)
        monkeypatch.chdir(tmp_path)

        dataset.add_images_from_path(path="images", embed=False)

        transport.ingestion.add_images_from_path.assert_called_once_with(
            collection_id=dataset.collection_id,
            path=str(tmp_path / "images"),
            allowed_extensions=None,
            embed=False,
            tag_depth=0,
            limit=None,
        )

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__file_path(
        self,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "file.txt"
        images_path.touch()

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match=r"File is not an image:.*file.txt"):
            dataset.add_images_from_path(path=images_path)

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__non_existent_dir(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "non_existent"

        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match=r"Path does not exist:.*non_existent"):
            dataset.add_images_from_path(path=images_path)

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__empty_dir(
        self,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "empty"
        images_path.mkdir()

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path)
        assert len(list(dataset)) == 0

    def test_dataset_add_images_from_path__corrupt_file(
        self,
        patch_collection: None,  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "corrupt"
        images_path.mkdir()
        image_path = images_path / "im1.jpg"
        image_path.write_text("corrupt data")

        dataset = ImageDataset.create(name="test_dataset")
        # The only file is broken, so every attempted file failed and the run raises loudly
        # instead of silently adding nothing.
        with pytest.raises(AllInputFilesFailedError):
            dataset.add_images_from_path(path=images_path)
        assert len(list(dataset)) == 0

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__recursion(
        self,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "my_dataset"
        images_path.mkdir()
        _create_sample_images(
            [
                images_path / "image1.jpg",
                images_path / "image2.png",
                images_path / "image3.BMP",
                images_path / "subfolder" / "im4.jpg",
            ]
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path / "*.*")
        assert len(list(dataset)) == 3

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__allowed_extensions(
        self,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "my_dataset"
        images_path.mkdir()
        _create_sample_images(
            [
                images_path / "image1.jpg",
                images_path / "image2.png",
                images_path / "image3.BMP",
                images_path / "subfolder" / "im4.jpg",
            ]
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path / "**" / "*.jpg")
        assert len(list(dataset)) == 2

        dataset_allowed_extensions = ImageDataset.create(name="test_dataset_allowed_extensions")
        dataset_allowed_extensions.add_images_from_path(
            path=images_path / "**", allowed_extensions=[".png", ".bmp"]
        )
        assert len(list(dataset_allowed_extensions)) == 2

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__duplication(
        self,
        caplog: pytest.LogCaptureFixture,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "my_dataset"
        images_path.mkdir()
        _create_sample_images(
            [
                images_path / "image1.jpg",
                images_path / "image2.png",
                images_path / "image3.BMP",
                images_path / "subfolder" / "im4.jpg",
            ]
        )

        caplog.set_level(logging.INFO)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path)

        _create_sample_images(
            [
                images_path / "image5.png",
                images_path / "image6.BMP",
            ]
        )

        # Only two are new, the other four are already in the dataset
        dataset.add_images_from_path(path=images_path)
        assert len(list(dataset)) == 6

        log_text = caplog.text
        assert "added=2, already_present=4" in log_text
        assert "Examples 'already_present':" in log_text
        assert f"{images_path}" in log_text

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__dont_embed(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        _create_sample_images([tmp_path / "image1.jpg"])

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=tmp_path, embed=False)

        # Check that embeddings were not created
        samples = dataset.query().to_list()
        assert len(samples) == 1
        assert count_sample_embeddings(session=db_session, sample_id=samples[0].sample_id) == 0

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__rerun_embeds_images_without_embedding(
        self,
        db_session: Session,
        mocker: Mocker,
        tmp_path: Path,
    ) -> None:
        _create_sample_images(image_paths=[tmp_path / "image1.jpg", tmp_path / "image2.jpg"])
        dataset = ImageDataset.create(name="test_dataset")
        # A run with embed=False leaves the images as an ingestion interrupted before embedding
        dataset.add_images_from_path(path=tmp_path, embed=False)
        embed_images_spy = mocker.spy(RandomEmbedder, "embed_images")

        dataset.add_images_from_path(path=tmp_path, embed=True)
        assert embed_images_spy.call_count == 1
        dataset.add_images_from_path(path=tmp_path, embed=True)

        assert _embedding_count_by_file_name(session=db_session, dataset=dataset) == {
            "image1.jpg": 1,
            "image2.jpg": 1,
        }
        # The second run with embed=True finds no image to embed
        assert embed_images_spy.call_count == 1

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__rerun_with_new_image_embeds_all_images(
        self,
        db_session: Session,
        tmp_path: Path,
    ) -> None:
        _create_sample_images(image_paths=[tmp_path / "image1.jpg"])
        dataset = ImageDataset.create(name="test_dataset")
        # A run with embed=False leaves the image as an ingestion interrupted before embedding
        dataset.add_images_from_path(path=tmp_path, embed=False)
        _create_sample_images(image_paths=[tmp_path / "image2.jpg"])

        dataset.add_images_from_path(path=tmp_path, embed=True)

        assert _embedding_count_by_file_name(session=db_session, dataset=dataset) == {
            "image1.jpg": 1,
            "image2.jpg": 1,
        }

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__embedder_dimension_mismatch(
        self,
        db_session: Session,
        mocker: Mocker,
        tmp_path: Path,
    ) -> None:
        _create_sample_images(image_paths=[tmp_path / "first" / "image1.jpg"])
        dataset = ImageDataset.create(name="test_dataset")
        _patch_registry(mocker=mocker, embedder=RandomEmbedder(dimension=3))
        dataset.add_images_from_path(path=tmp_path / "first")
        _patch_registry(mocker=mocker, embedder=RandomEmbedder(dimension=4))
        _create_sample_images(image_paths=[tmp_path / "second" / "image2.jpg"])

        with pytest.raises(ValueError, match=r"does not match"):
            dataset.add_images_from_path(path=tmp_path / "second")
        # The new image is stored without an embedding
        assert _embedding_count_by_file_name(session=db_session, dataset=dataset) == {
            "image1.jpg": 1,
            "image2.jpg": 0,
        }

        _patch_registry(mocker=mocker, embedder=RandomEmbedder(dimension=3))
        dataset.add_images_from_path(path=tmp_path / "second")

        # Adding the images again with the right embedder embeds the image
        assert _embedding_count_by_file_name(session=db_session, dataset=dataset) == {
            "image1.jpg": 1,
            "image2.jpg": 1,
        }

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__limit(
        self,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "my_dataset"
        images_path.mkdir()
        created = [
            images_path / "image1.jpg",
            images_path / "image2.png",
            images_path / "image3.bmp",
            images_path / "image4.tif",
        ]
        _create_sample_images(created)

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path, limit=2)

        samples = dataset.query().to_list()
        assert len(samples) == 2
        # The loaded files are a subset of the available files.
        assert {s.file_name for s in samples} <= {p.name for p in created}

    @pytest.mark.usefixtures("both_transports")
    def test_dataset_add_images_from_path__limit_larger_than_total(
        self,
        tmp_path: Path,
    ) -> None:
        images_path = tmp_path / "my_dataset"
        images_path.mkdir()
        _create_sample_images(
            [
                images_path / "image1.jpg",
                images_path / "image2.png",
            ]
        )

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_images_from_path(path=images_path, limit=10)

        assert len(list(dataset)) == 2

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.parametrize("limit", [0, -1])
    def test_dataset_add_images_from_path__invalid_limit(
        self,
        tmp_path: Path,
        limit: int,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match=r"limit must be greater than 0"):
            dataset.add_images_from_path(path=tmp_path, limit=limit)

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.parametrize("tag_depth", [-1, -5])
    def test_dataset_add_images_from_path__invalid_tag_depth(
        self,
        tmp_path: Path,
        tag_depth: int,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match="tag_depth must be non-negative"):
            dataset.add_images_from_path(path=tmp_path, tag_depth=tag_depth)

    @pytest.mark.usefixtures("both_transports")
    def test_add_images_from_path_calls_tag_samples_by_directory(
        self,
        db_session: Session,
        tmp_path: Path,
        mocker: Mocker,
    ) -> None:
        """Tests that ImageDataset.add_images_from_path correctly calls the helper."""
        spy_tagger = mocker.spy(add_images, "tag_samples_by_directory")

        _create_sample_images([tmp_path / "image1.jpg"])
        dataset = ImageDataset.create(name="test_dataset")

        dataset.add_images_from_path(path=str(tmp_path), tag_depth=0, embed=False)

        spy_tagger.assert_called_once_with(
            session=db_session,
            collection_id=dataset.collection_id,
            input_path=str(tmp_path),
            sample_ids=mocker.ANY,
            tag_depth=0,
        )


def _create_sample_images(image_paths: list[Path]) -> None:
    for image_path in image_paths:
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10)).save(image_path)


def _patch_registry(mocker: Mocker, embedder: RandomEmbedder) -> None:
    """Replace the process-wide registry with one that holds only ``embedder``."""
    registry = EmbedderRegistry()
    registry.register(embedder=embedder)
    mocker.patch.object(embedder_registry, "get_registry", return_value=registry)


def _embedding_count_by_file_name(session: Session, dataset: ImageDataset) -> dict[str, int]:
    return {
        sample.file_name: count_sample_embeddings(session=session, sample_id=sample.sample_id)
        for sample in dataset.query().to_list()
    }
