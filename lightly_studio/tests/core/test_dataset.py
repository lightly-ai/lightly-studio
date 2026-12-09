from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import numpy as np
import pytest
import torch
from numpy.typing import ArrayLike
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.analytics import tracking
from lightly_studio.core import sample_writes
from lightly_studio.core.annotation import CreateClassification
from lightly_studio.core.annotation.object_detection import ObjectDetectionAnnotation
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.order_by import OrderByField
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.core.video.video_sample import VideoSample
from lightly_studio.database import db_manager
from lightly_studio.embed.embedder_registry import EmbedderRegistry, NoEmbedderReason
from lightly_studio.models.collection import (
    CollectionCreate,
    CollectionWithoutChildrenView,
    SampleType,
)
from lightly_studio.resolvers import (
    annotation_resolver,
    collection_embedding_model_resolver,
    image_resolver,
    metadata_resolver,
    sample_embedding_resolver,
    tag_resolver,
)
from lightly_studio.transport import active_transport
from lightly_studio.transport.local.local_ingestion_transport import LocalIngestionTransport
from tests.helpers_resolvers import (
    ImageStub,
    create_annotation,
    create_annotation_label,
    create_collection,
    create_embedding_model,
    create_image,
    create_images,
    create_samples_with_embeddings,
    create_tag,
)
from tests.resolvers.video.helpers import VideoStub, create_video


class TestDataset:
    def test_session(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")

        with pytest.warns(DeprecationWarning, match="dataset.session is deprecated") as record:
            session = dataset.session

        assert session is db_manager.persistent_session()
        assert record[0].filename == __file__

    def test_session__remote(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        mocker.patch.object(db_manager._client_mode, "remote", True)

        with (
            pytest.warns(DeprecationWarning, match="dataset.session"),
            pytest.raises(NotImplementedError),
        ):
            _ = dataset.session

    def test_create(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        assert dataset.name == "test_dataset"
        # Validate that the CollectionTable is created correctly
        assert dataset._inner.name == "test_dataset"
        samples = image_resolver.get_all_by_collection_id(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
        ).samples
        assert len(samples) == 0

        # Test creating a second dataset with a default name
        dataset2 = ImageDataset.create()
        assert dataset2.name == "default_dataset"

    def test_create__duplicate_names(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        ImageDataset.create(name="test_dataset")

        with pytest.raises(ValueError, match="already exists"):
            ImageDataset.create(name="test_dataset")

    def test_create__transport(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        view = ImageDataset.create(name="dataset1")._inner
        transport = mocker.Mock()
        transport.collections.create.return_value = view
        mocker.patch.object(active_transport._active, "transport", transport)

        dataset = ImageDataset.create(name="dataset1")

        assert dataset.collection_id == view.collection_id
        transport.collections.create.assert_called_once_with(
            collection=CollectionCreate(name="dataset1", sample_type=SampleType.IMAGE)
        )

    def test_create__sample_type(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        assert dataset._inner.sample_type == SampleType.VIDEO

    @pytest.mark.usefixtures("both_transports")
    def test_load(self, db_session: Session) -> None:
        collection1 = create_collection(session=db_session, collection_name="dataset1")
        create_collection(session=db_session, collection_name="dataset2")

        # Load an existing dataset
        loaded_dataset1 = ImageDataset.load(name="dataset1")
        assert loaded_dataset1.name == "dataset1"
        assert loaded_dataset1.collection_id == collection1.collection_id

        # Load non-existent dataset
        with pytest.raises(ValueError, match="Dataset with name 'non_existent' not found"):
            ImageDataset.load(name="non_existent")

    def test_load__remote(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        dataset = ImageDataset.create(name="dataset1")
        view = CollectionWithoutChildrenView.model_validate(dataset._inner)
        transport = mocker.Mock()
        transport.collections.get_by_name.return_value = view
        mocker.patch.object(active_transport._active, "transport", transport)
        get_engine = mocker.spy(db_manager, "get_engine")

        loaded = ImageDataset.load(name="dataset1")

        assert (loaded.name, loaded.collection_id) == ("dataset1", dataset.collection_id)
        transport.collections.get_by_name.assert_called_once_with(
            name="dataset1", parent_collection_id=None
        )
        get_engine.assert_not_called()

    @pytest.mark.usefixtures("both_transports")
    def test_load__default_name(self, db_session: Session) -> None:
        collection1 = create_collection(session=db_session, collection_name="default_dataset")
        create_collection(session=db_session, collection_name="dataset2")

        loaded_dataset1 = ImageDataset.load()
        assert loaded_dataset1.collection_id == collection1.collection_id

    def test_load_or_create(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        # Create a dataset
        dataset1 = ImageDataset.create(name="dataset1")

        # Load existing dataset
        loaded_dataset1 = ImageDataset.load_or_create(name="dataset1")
        assert loaded_dataset1.collection_id == dataset1.collection_id

        # Create new dataset
        new_dataset = ImageDataset.load_or_create(name="new_dataset")
        assert new_dataset.name == "new_dataset"
        assert new_dataset.collection_id != dataset1.collection_id

    def test_load_or_create__default_name(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        # Create a dataset with default name
        dataset1 = ImageDataset.load_or_create()
        assert dataset1.name == "default_dataset"

        # Load existing dataset with default name
        loaded_dataset1 = ImageDataset.load_or_create()
        assert loaded_dataset1.collection_id == dataset1.collection_id

    def test_load_or_create__sample_type(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.load_or_create()
        assert dataset._inner.sample_type == SampleType.VIDEO

    def test_load_or_create__sample_type_mismatch(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        ImageDataset.create(name="mismatch_test")
        with pytest.raises(
            ValueError, match="already exists with sample type 'image', but 'video' was requested"
        ):
            VideoDataset.load_or_create(name="mismatch_test")

    @pytest.mark.usefixtures("both_transports")
    def test_iterable(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        images = [
            ImageStub(path="/path/to/image0.jpg", width=640, height=480),
            ImageStub(path="/path/to/image1.jpg", width=640, height=480),
            ImageStub(path="/path/to/image2.jpg", width=1024, height=768),
        ]
        create_images(db_session=db_session, collection_id=collection.collection_id, images=images)
        dataset = ImageDataset.load(name="test_dataset")

        # Collect samples using the iterator interface
        collected_samples = sorted(iter(dataset), key=lambda sample: sample.file_path_abs)

        assert len(collected_samples) == 3
        assert collected_samples[0].file_path_abs == "/path/to/image0.jpg"
        assert collected_samples[0].height == 480
        assert collected_samples[0].width == 640
        assert collected_samples[1].file_path_abs == "/path/to/image1.jpg"
        assert collected_samples[1].height == 480
        assert collected_samples[1].width == 640
        assert collected_samples[2].file_path_abs == "/path/to/image2.jpg"
        assert collected_samples[2].height == 768
        assert collected_samples[2].width == 1024

    @pytest.mark.usefixtures("both_transports")
    def test_get_sample(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")

        image1 = create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/image1.jpg",
            width=640,
            height=480,
        )
        image2 = create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/image2.jpg",
            width=640,
            height=480,
        )

        dataset = ImageDataset.load(name="test_dataset")
        out_sample1 = dataset.get_sample(sample_id=image1.sample_id)
        assert out_sample1.sample_id == image1.sample_id
        assert out_sample1.file_name == "image1.jpg"

        out_sample2 = dataset.get_sample(sample_id=image2.sample_id)
        assert out_sample2.sample_id == image2.sample_id
        assert out_sample2.file_name == "image2.jpg"

    def test_get_sample__video(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        video = create_video(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/path/to/video1.mp4", fps=25.0),
        )

        sample = dataset.get_sample(sample_id=video.sample_id)

        assert isinstance(sample, VideoSample)
        assert sample.sample_id == video.sample_id
        assert sample.file_name == "video1.mp4"
        assert sample.fps == 25.0

    def test_get_sample__other_sample_type(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = VideoDataset.create(name="test_dataset")
        image_collection = create_collection(session=db_manager.persistent_session())
        image = create_image(
            session=db_manager.persistent_session(),
            collection_id=image_collection.collection_id,
            file_path_abs="/path/to/image1.jpg",
        )

        with pytest.raises(IndexError, match="No sample found"):
            dataset.get_sample(sample_id=image.sample_id)

    def test_update_sample(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        # Create a dataset and add samples to it
        dataset = ImageDataset.create(name="test_dataset")

        image = create_image(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/image1.jpg",
            width=640,
            height=480,
        )
        sample_to_update = dataset.get_sample(sample_id=image.sample_id)
        # add a tag so that the sample ID is used as foreign key somewhere
        sample_to_update.add_tag("tag1")
        sample_to_update.file_path_abs = "/new/path/to/image1_renamed.jpg"
        assert sample_to_update.file_path_abs == "/new/path/to/image1_renamed.jpg"

    @pytest.mark.usefixtures("both_transports")
    def test_get_sample__empty(self, db_session: Session) -> None:
        create_collection(session=db_session, collection_name="test_dataset")
        dataset = ImageDataset.load(name="test_dataset")
        sample_id_mod = UUID(int=123)

        # Assert that an error is raised when trying to get a non-existent sample by file_path
        with pytest.raises(IndexError, match=f"No sample found for sample_id: {sample_id_mod}"):
            _ = dataset.get_sample(sample_id=sample_id_mod)

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    def test_get_sample__transport(
        self,
        patch_collection: None,  # noqa: ARG002
        connect_transport: Callable[[], None],
    ) -> None:
        session = db_manager.persistent_session()
        collection_id = ImageDataset.create(name="my_dataset").collection_id
        image = create_image(
            session=session, collection_id=collection_id, file_path_abs="/a.png", width=200
        )
        connect_transport()
        dataset = ImageDataset.load(name="my_dataset")

        sample = dataset.get_sample(sample_id=image.sample_id)

        assert (sample.sample_id, sample.file_name, sample.width) == (image.sample_id, "a.png", 200)

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    def test_get_sample__transport_not_found(
        self,
        patch_collection: None,  # noqa: ARG002
        connect_transport: Callable[[], None],
    ) -> None:
        ImageDataset.create(name="my_dataset")
        connect_transport()
        dataset = ImageDataset.load(name="my_dataset")

        with pytest.raises(IndexError, match="No sample found"):
            dataset.get_sample(sample_id=UUID(int=1))

    @pytest.mark.usefixtures("both_transports")
    def test_query(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        image1 = create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/image1.jpg",
        )
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/image2.jpg",
        )
        dataset = ImageDataset.load(name="test_dataset")
        samples = dataset.query().match(ImageSampleField.file_name == "image1.jpg").to_list()
        assert len(samples) == 1
        assert samples[0].sample_id == image1.sample_id

    @pytest.mark.usefixtures("both_transports")
    def test_match(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        image1 = create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/image1.jpg",
        )
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/image2.jpg",
        )
        dataset = ImageDataset.load(name="test_dataset")
        samples = dataset.match(ImageSampleField.file_name == "image1.jpg").to_list()
        assert len(samples) == 1
        assert samples[0].sample_id == image1.sample_id

    @pytest.mark.usefixtures("both_transports")
    def test_slice(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/zebra.jpg",
        )
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/alpha.jpg",
        )
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/beta.jpg",
        )

        dataset = ImageDataset.load(name="test_dataset")
        result_samples = dataset.slice(offset=0, limit=2).to_list()
        assert len(result_samples) == 2
        # Should be the first two samples: zebra.jpg, alpha.jpg
        assert result_samples[0].file_name == "zebra.jpg"
        assert result_samples[1].file_name == "alpha.jpg"

        # Try the same test but using [1:3] instead of .slice()
        result_samples = dataset[1:3].to_list()
        assert len(result_samples) == 2
        # Should be the last two samples: alpha.jpg, beta.jpg
        assert result_samples[0].file_name == "alpha.jpg"
        assert result_samples[1].file_name == "beta.jpg"

    @pytest.mark.usefixtures("both_transports")
    def test_order_by(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/zebra.jpg",
        )
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/alpha.jpg",
        )
        create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/beta.jpg",
        )
        dataset = ImageDataset.load(name="test_dataset")
        result_samples = dataset.order_by(OrderByField(ImageSampleField.file_name).desc()).to_list()

        assert len(result_samples) == 3
        # Should be ordered reverse alphabetically: zebra.jpg, beta.jpg, alpha.jpg
        assert result_samples[0].file_name == "zebra.jpg"
        assert result_samples[1].file_name == "beta.jpg"
        assert result_samples[2].file_name == "alpha.jpg"

    @pytest.mark.usefixtures("both_transports")
    @pytest.mark.remote_unsupported(reason="The transport cannot get the annotations of a sample.")
    def test_annotations(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        image = create_image(
            session=db_session,
            collection_id=collection.collection_id,
            file_path_abs="/path/to/zebra.jpg",
        )
        zebra_label = create_annotation_label(
            session=db_session,
            root_collection_id=collection.collection_id,
            label_name="zebra",
        )
        create_annotation(
            session=db_session,
            collection_id=collection.collection_id,
            sample_id=image.sample_id,
            annotation_label_id=zebra_label.annotation_label_id,
        )

        dataset = ImageDataset.load(name="test_dataset")
        samples = list(dataset)
        assert len(samples) == 1
        annotations = samples[0].annotations
        assert len(annotations) == 1
        assert annotations[0].class_name == "zebra"
        assert annotations[0].confidence is None
        assert isinstance(annotations[0], ObjectDetectionAnnotation)

    @pytest.mark.usefixtures("both_transports")
    def test_update_metadata(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        image = create_image(session=db_session, collection_id=collection.collection_id)
        dataset = ImageDataset.load(name="test_dataset")

        dataset.update_metadata(sample_metadata=[(image.sample_id, {"weather": "sunny"})])

        row = metadata_resolver.get_by_sample_id(session=db_session, sample_id=image.sample_id)
        assert row is not None
        assert row.data == {"weather": "sunny"}

    @pytest.mark.usefixtures("both_transports")
    def test_add_annotation__batch(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        image = create_image(session=db_session, collection_id=collection.collection_id)
        dataset = ImageDataset.load(name="test_dataset")

        with dataset.batch():
            for sample in dataset:
                sample.add_annotation(CreateClassification(class_name="cat"))

        annotations = annotation_resolver.get_all_by_parent_sample_ids(
            session=db_session, parent_sample_ids=[image.sample_id]
        )
        class_names = [
            annotation.annotation_label.annotation_label_name for annotation in annotations
        ]
        assert class_names == ["cat"]

    @pytest.mark.usefixtures("both_transports")
    def test_compute_typicality_metadata(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        embedding_model = create_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="example_embedding_model",
            set_as_default=True,
        )
        create_samples_with_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_id=embedding_model.embedding_model_id,
            images_and_embeddings=[
                (ImageStub(path="sample0.jpg"), [1.0, 0.0, 0.0]),
                (ImageStub(path="sample1.jpg"), [0.0, 1.0, 0.0]),
                (ImageStub(path="sample2.jpg"), [0.0, 1.0, 1.0]),
            ],
        )
        dataset = ImageDataset.load(name="test_dataset")

        dataset.compute_typicality_metadata()
        samples = list(dataset.query())
        assert samples[0].metadata["typicality"] == pytest.approx(0.3225063)
        assert samples[1].metadata["typicality"] == pytest.approx(0.4222289)
        assert samples[2].metadata["typicality"] == pytest.approx(0.3853082)

    @pytest.mark.usefixtures("both_transports")
    def test_compute_similarity_metadata(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        embedding_model = create_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="example_embedding_model",
            set_as_default=True,
        )
        create_samples_with_embeddings(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_id=embedding_model.embedding_model_id,
            images_and_embeddings=[
                (ImageStub(path="img0.jpg"), [1.0, 0.0, 0.0]),
                (ImageStub(path="img1.jpg"), [0.9, 0.0, 0.0]),
                (ImageStub(path="img2.jpg"), [0.0, 1.0, 0.0]),
                (ImageStub(path="img3.jpg"), [0.0, 0.0, 1.0]),
            ],
        )
        dataset = ImageDataset.load(name="test_dataset")
        samples = list(dataset.query())
        query_tag = create_tag(
            session=db_session, collection_id=collection.collection_id, tag_name="query"
        )
        tag_resolver.add_sample_ids_to_tag_id(
            session=db_session,
            tag_id=query_tag.tag_id,
            sample_ids=[samples[0].sample_id, samples[2].sample_id],
        )

        metadata_name = dataset.compute_similarity_metadata(query_tag_name="query")
        assert metadata_name.startswith("similarity_query_20")

        enriched_samples = list(dataset.query())
        # The nearest neighbor of embedding1 is embedding0 with distance 0.1.
        # The nearest neighbor of embedding3 is embedding2 with distance sqrt(2).
        # Distance to the nearest neighbor is converted to similarity score, which is inversely
        # proportional to distance. Similarity of sample1 is therefore higher than similarity of
        # sample3.
        assert enriched_samples[1].metadata[metadata_name] == pytest.approx(0.7678481)
        assert enriched_samples[3].metadata[metadata_name] == pytest.approx(0.023853203)

        # The query samples have the maximum similarity value of 1.0.
        assert enriched_samples[0].metadata[metadata_name] == 1.0
        assert enriched_samples[2].metadata[metadata_name] == 1.0

    @pytest.mark.usefixtures("both_transports")
    def test_compute_similarity_metadata__unknown_tag(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        create_embedding_model(
            session=db_session, collection_id=collection.collection_id, set_as_default=True
        )
        dataset = ImageDataset.load(name="test_dataset")

        with pytest.raises(ValueError, match=r"^Query tag not found$"):
            dataset.compute_similarity_metadata(query_tag_name="unknown")

    @pytest.mark.usefixtures("both_transports")
    def test_add_embeddings(self, db_session: Session, mocker: MockerFixture) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        images = create_images(
            db_session=db_session,
            collection_id=collection.collection_id,
            images=[ImageStub(path="a.jpg"), ImageStub(path="b.jpg")],
        )
        sample_ids = [image.sample_id for image in images]
        dataset = ImageDataset.load(name="test_dataset")
        track = mocker.patch.object(tracking, "track")

        dataset.add_embeddings(
            sample_ids=sample_ids,
            embeddings=np.array([[1.0, 0.0], [0.0, 1.0]]),
            embedding_model_name="my_model",
        )

        model_id = collection_embedding_model_resolver.get_model_id_by_name(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="my_model",
        )
        rows = sample_embedding_resolver.get_by_sample_ids(
            session=db_session, sample_ids=sample_ids, embedding_model_id=model_id
        )
        assert [list(row.embedding) for row in rows] == [[1.0, 0.0], [0.0, 1.0]]
        track.assert_called_once_with(
            event=tracking.EMBEDDINGS_ADDED,
            properties={
                "source": "sdk",
                "sample_count": 2,
                "remote": active_transport.is_remote(),
            },
        )

    def test_add_embeddings__compute_typicality_metadata(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        images = create_images(
            db_session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            images=[ImageStub(path="a.jpg"), ImageStub(path="b.jpg"), ImageStub(path="c.jpg")],
        )
        dataset.add_embeddings(
            sample_ids=[image.sample_id for image in images],
            embeddings=np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0]]),
            embedding_model_name="my_model",
        )

        dataset.compute_typicality_metadata(embedding_model_name="my_model")

        typicality = [
            dataset.get_sample(sample_id=image.sample_id).metadata["typicality"] for image in images
        ]
        # The same values as for the stored embeddings in `test_compute_typicality_metadata`.
        assert typicality == pytest.approx([0.3225063, 0.4222289, 0.3853082])

    def test_add_embeddings__compute_similarity_metadata(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        images = create_images(
            db_session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            images=[ImageStub(path=f"img{index}.jpg") for index in range(4)],
        )
        dataset.add_embeddings(
            sample_ids=[image.sample_id for image in images],
            embeddings=np.array(
                [[1.0, 0.0, 0.0], [0.9, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
            ),
            embedding_model_name="my_model",
        )
        query_tag = create_tag(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            tag_name="query",
        )
        tag_resolver.add_sample_ids_to_tag_id(
            session=db_manager.persistent_session(),
            tag_id=query_tag.tag_id,
            sample_ids=[images[0].sample_id, images[2].sample_id],
        )

        metadata_name = dataset.compute_similarity_metadata(
            query_tag_name="query", embedding_model_name="my_model"
        )

        similarity = [
            dataset.get_sample(sample_id=image.sample_id).metadata[metadata_name]
            for image in images
        ]
        # The same values as for the stored embeddings in `test_compute_similarity_metadata`.
        assert similarity == pytest.approx([1.0, 0.7678481, 1.0, 0.023853203])

    def test_add_embeddings__diverse_sampling(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        images = create_images(
            db_session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            images=[ImageStub(path=f"img{index}.jpg") for index in range(4)],
        )
        dataset.add_embeddings(
            sample_ids=[image.sample_id for image in images],
            embeddings=np.array(
                [[1.0, 0.0, 0.0], [0.99, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
            ),
            embedding_model_name="my_model",
        )

        dataset.query().sampling().diverse(
            n_samples_to_select=3,
            sampling_result_tag_name="diverse",
            embedding_model_name="my_model",
        )

        selected = {sample.sample_id for sample in dataset if "diverse" in sample.tags}
        # The first two embeddings are almost the same, so only one of them is selected.
        assert len(selected) == 3
        assert {images[2].sample_id, images[3].sample_id} <= selected

    @pytest.mark.parametrize(
        "embeddings",
        [[[1, 0], [0, 1]], torch.tensor([[1.0, 0.0], [0.0, 1.0]])],
        ids=["list", "tensor"],
    )
    def test_add_embeddings__array_like(
        self,
        patch_collection: None,  # noqa: ARG002
        embeddings: ArrayLike,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        images = create_images(
            db_session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            images=[ImageStub(path="a.jpg"), ImageStub(path="b.jpg")],
        )
        sample_ids = [image.sample_id for image in images]

        dataset.add_embeddings(
            sample_ids=sample_ids, embeddings=embeddings, embedding_model_name="my_model"
        )

        model_id = collection_embedding_model_resolver.get_model_id_by_name(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            embedding_model_name="my_model",
        )
        rows = sample_embedding_resolver.get_by_sample_ids(
            session=db_manager.persistent_session(),
            sample_ids=sample_ids,
            embedding_model_id=model_id,
        )
        assert [list(row.embedding) for row in rows] == [[1.0, 0.0], [0.0, 1.0]]

    def test_batch(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        create_images(
            db_session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            images=[ImageStub(path="img0.jpg"), ImageStub(path="img1.jpg")],
        )
        tag_transport = active_transport.get_transport().tags
        add_to_samples = mocker.spy(tag_transport, "add_to_samples")

        with dataset.batch():
            for sample in dataset:
                sample.add_tag("reviewed")
                sample.metadata["score"] = 0.5
                sample.add_caption("a caption")
            assert all(sample.tags == set() for sample in dataset)

        add_to_samples.assert_called_once()
        for sample in dataset:
            assert sample.tags == {"reviewed"}
            assert sample.metadata["score"] == 0.5
            assert sample.captions == ["a caption"]

    def test_batch__annotations(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        create_images(
            db_session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            images=[ImageStub(path="img0.jpg"), ImageStub(path="img1.jpg")],
        )
        for sample in dataset:
            sample.add_annotation(CreateClassification(class_name="old"))
        annotation_transport = active_transport.get_transport().annotations
        create = mocker.spy(annotation_transport, "create")
        delete = mocker.spy(annotation_transport, "delete")

        with dataset.batch():
            for sample in dataset:
                (old_annotation,) = sample.annotations
                sample.delete_annotation(old_annotation)
                sample.add_annotation(CreateClassification(class_name="new"))

        create.assert_called_once()
        delete.assert_called_once()
        for sample in dataset:
            assert [annotation.class_name for annotation in sample.annotations] == ["new"]

    @pytest.mark.usefixtures("both_transports")
    def test_batch__captions(self, db_session: Session) -> None:
        collection = create_collection(session=db_session, collection_name="test_dataset")
        create_image(session=db_session, collection_id=collection.collection_id)
        dataset = ImageDataset.load(name="test_dataset")
        (sample,) = dataset
        sample.add_caption("old")

        with dataset.batch():
            for sample in dataset:
                sample.captions = ["new"]

        assert [sample.captions for sample in dataset] == [["new"]]

    def test_batch__tags_setter_after_add_tag(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        sample = _create_sample(dataset=dataset)

        with dataset.batch():
            sample.add_tag("a")
            sample.tags = ["b"]

        assert sample.tags == {"b"}

    def test_batch__tags_setter_after_remove_tag(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        sample = _create_sample(dataset=dataset)
        sample.add_tag("b")

        with dataset.batch():
            sample.remove_tag("b")
            sample.tags = ["b"]

        assert sample.tags == {"b"}

    def test_batch__captions_setter_twice(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        sample = _create_sample(dataset=dataset)
        sample.add_caption("old")

        with dataset.batch():
            sample.captions = ["a"]
            sample.captions = ["b"]

        assert sample.captions == ["b"]

    def test_batch__captions_setter_after_add_caption(
        self,
        patch_collection: None,  # noqa: ARG002
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        sample = _create_sample(dataset=dataset)

        with dataset.batch():
            sample.add_caption("x")
            sample.captions = ["y"]

        assert sample.captions == ["y"]

    def test_batch__resets_single_write_count(
        self,
        patch_collection: None,  # noqa: ARG002
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")

        for _ in range(49):
            sample_writes.count_single_write()
        with dataset.batch():
            pass
        sample_writes.count_single_write()

        assert not any("dataset.batch()" in record.message for record in caplog.records)


def test_generate_embeddings(
    patch_collection: None,  # noqa: ARG001
) -> None:
    session = db_manager.persistent_session()
    dataset = create_collection(session=session)
    image1 = create_image(session=session, collection_id=dataset.collection_id)

    assert len(image1.sample.embeddings) == 0

    LocalIngestionTransport().embed_images(
        collection_id=dataset.collection_id,
        sample_ids=[image1.sample_id],
    )
    assert len(image1.sample.embeddings) == 1


def test_generate_embeddings__no_generator(
    mocker: MockerFixture,
    patch_collection: None,  # noqa: ARG001
) -> None:
    mocker.patch.object(
        EmbedderRegistry,
        "get_embedder",
        return_value=NoEmbedderReason.UNAVAILABLE,
    )

    session = db_manager.persistent_session()
    dataset = create_collection(session=session)
    image1 = create_image(session=session, collection_id=dataset.collection_id)
    assert len(image1.sample.embeddings) == 0

    LocalIngestionTransport().embed_images(
        collection_id=dataset.collection_id,
        sample_ids=[image1.sample_id],
    )
    assert len(image1.sample.embeddings) == 0


def test_generate_embeddings__empty_sample_ids(
    mocker: MockerFixture,
    patch_collection: None,  # noqa: ARG001
) -> None:
    spy_get_embedder = mocker.spy(EmbedderRegistry, "get_embedder")

    session = db_manager.persistent_session()
    dataset = create_collection(session=session)

    LocalIngestionTransport().embed_images(
        collection_id=dataset.collection_id,
        sample_ids=[],
    )

    # Embedder resolution should be skipped when sample_ids is empty.
    spy_get_embedder.assert_not_called()


def test_generate_embeddings__rerun_embeds_missing_samples(
    patch_collection: None,  # noqa: ARG001
) -> None:
    session = db_manager.persistent_session()
    dataset = create_collection(session=session)
    image1 = create_image(
        session=session, collection_id=dataset.collection_id, file_path_abs="/path/to/1.png"
    )
    LocalIngestionTransport().embed_images(
        collection_id=dataset.collection_id,
        sample_ids=[image1.sample_id],
    )
    # This image has no embedding, as after an embedder failure
    image2 = create_image(
        session=session, collection_id=dataset.collection_id, file_path_abs="/path/to/2.png"
    )

    LocalIngestionTransport().embed_images(
        collection_id=dataset.collection_id,
        sample_ids=[],
    )

    assert len(image1.sample.embeddings) == 1
    assert len(image2.sample.embeddings) == 1


def _create_sample(dataset: ImageDataset) -> ImageSample:
    create_images(
        db_session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        images=[ImageStub(path="img0.jpg")],
    )
    return next(iter(dataset))
