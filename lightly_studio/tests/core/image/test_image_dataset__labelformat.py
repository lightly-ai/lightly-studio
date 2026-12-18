from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import pytest
from labelformat.formats.labelformat import LabelformatObjectDetectionInput
from labelformat.model.bounding_box import BoundingBox
from labelformat.model.category import Category
from labelformat.model.image import Image
from labelformat.model.object_detection import (
    ImageObjectDetection,
    SingleObjectDetection,
)
from pytest_mock import MockerFixture
from sqlmodel import Session, select

from lightly_studio import ImageDataset
from lightly_studio.core.image import add_images
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.annotation_label import AnnotationLabelTable
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import (
    EvaluationRunCreate,
    EvaluationRunTable,
    EvaluationTaskType,
)
from lightly_studio.models.image import ImageTable
from lightly_studio.resolvers import collection_resolver, evaluation_run_resolver
from tests.helpers_resolvers import count_sample_embeddings, create_collection


@pytest.fixture
def assume_referenced_files_exist(mocker: MockerFixture) -> None:
    mocker.patch.object(add_images, "_file_exists", return_value=True)


class TestDataset:
    @pytest.mark.parametrize("with_confidence", [True, False])
    def test_from_labelformat(
        self,
        patch_collection: None,  # noqa: ARG002
        assume_referenced_files_exist: None,  # noqa: ARG002
        with_confidence: bool,
    ) -> None:
        # Arrange
        dataset_name = f"test_dataset_{with_confidence}"
        image_folder_path = f"/fake/path/images_{with_confidence}"
        label_input = _get_input(filename="image.jpg", with_confidence=with_confidence)

        dataset = ImageDataset.create(name=dataset_name)
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path=image_folder_path,
        )
        assert dataset.name == dataset_name

        # Assert
        session = db_manager.persistent_session()

        # Check labels
        labels = session.exec(select(AnnotationLabelTable)).all()
        assert len(labels) == 3
        label_names = {lbl.annotation_label_name for lbl in labels}
        assert label_names == {"cat", "dog", "cow"}

        # Check sample
        sample = session.exec(select(ImageTable)).first()
        assert sample is not None
        assert sample.file_name == "image.jpg"
        assert sample.width == 100
        assert sample.height == 200
        assert sample.file_path_abs == str(Path(image_folder_path).absolute() / "image.jpg")
        assert len(sample.sample.embeddings) == 1  # An embedding should be created

        # Check annotations
        annotations = session.exec(select(AnnotationBaseTable)).all()
        assert len(annotations) == 2

        # Find dog and cat annotations by their label
        dog_annotation = next(
            (ann for ann in annotations if ann.annotation_label.annotation_label_name == "dog"),
        )
        cat_annotation = next(
            (ann for ann in annotations if ann.annotation_label.annotation_label_name == "cat"),
        )

        dog_details = dog_annotation.object_detection_details

        assert dog_details is not None
        # Check dog annotation
        assert dog_details.x == pytest.approx(10.0)
        assert dog_details.y == pytest.approx(20.0)
        assert dog_details.width == pytest.approx(20.0)  # 30 - 10 = 20
        assert dog_details.height == pytest.approx(20.0)  # 40 - 20 = 20
        assert dog_annotation.confidence == (pytest.approx(0.4) if with_confidence else None)

        cat_details = cat_annotation.object_detection_details
        # Check cat annotation
        assert cat_details is not None
        assert cat_details.x == pytest.approx(50.0)
        assert cat_details.y == pytest.approx(60.0)
        assert cat_details.width == pytest.approx(20.0)  # 70 - 50 = 20
        assert cat_details.height == pytest.approx(20.0)  # 80 - 60 = 20
        assert cat_annotation.confidence == (pytest.approx(0.8) if with_confidence else None)

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection", "assume_referenced_files_exist")
    def test_from_labelformat__cloud_images_path(
        self,
        connect_transport: Callable[[], None],
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        connect_transport()
        dataset.add_samples_from_labelformat(
            input_labels=_get_input(filename="image.jpg"),
            images_path="s3://bucket/images",
            embed=False,
            embed_annotations=False,
        )

        samples = dataset.query().to_list()
        assert [sample.file_path_abs for sample in samples] == ["s3://bucket/images/image.jpg"]

    def test_from_labelformat__duplication(
        self,
        patch_collection: None,  # noqa: ARG002
        assume_referenced_files_exist: None,  # noqa: ARG002
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        # Arrange
        dataset_name = "test_dataset"
        image_folder_path = "/fake/path/images"
        label_input = _get_input(filename="image.jpg")

        caplog.set_level(logging.INFO, logger="lightly_studio.core.file_outcome_report")

        dataset = ImageDataset.create(name=dataset_name)
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path=image_folder_path,
        )

        # Adding a new one
        label_input = _get_input(filename="new.jpg")
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path=image_folder_path,
        )

        assert len(list(dataset)) == 2

        # Adding a duplicate
        label_input = _get_input(filename="image.jpg")
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path=image_folder_path,
        )

        assert len(list(dataset)) == 2

        log_text = caplog.text
        assert "added=0, already_present=1" in log_text
        assert "Examples 'already_present':" in log_text
        assert "/fake/path/images/image.jpg" in log_text

    def test_from_labelformat__annotations_synced_images(
        self,
        patch_collection: None,  # noqa: ARG002
        assume_referenced_files_exist: None,  # noqa: ARG002
    ) -> None:
        # This test is to ensure that the images and annotations stay in sync while loading.
        # In the past, the image file paths got processed separately causing non matching pairs

        # Arrange
        dataset_name = "test_dataset"
        image_folder_path = "/fake/path/images"
        label_input = _get_input_multi()
        # image1: 020.jpg -> cat
        # image2: 001.jpg -> dog

        dataset = ImageDataset.create(name=dataset_name)
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path=image_folder_path,
        )

        samples = list(dataset)
        samples = sorted(samples, key=lambda sample: sample.file_path_abs)

        # Verify first image and annotation
        annotation = samples[0].annotations[0]
        assert samples[0].file_name == "001.jpg"
        assert annotation.class_name == "dog"

        # Verify first image and annotation
        annotation = samples[1].annotations[0]
        assert samples[1].file_name == "020.jpg"
        assert annotation.class_name == "cat"

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection", "assume_referenced_files_exist")
    def test_from_labelformat__second_run_keeps_evaluation_run_current(
        self,
        connect_transport: Callable[[], None],
    ) -> None:
        label_input = _get_input_with_unannotated(
            unannotated_filenames=["empty.jpg"], annotated_filenames=["dog.jpg"]
        )
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path="/fake/path/images",
            embed=False,
            annotation_source="gt",
            embed_annotations=False,
        )
        session = db_manager.persistent_session()
        run = _create_evaluation_run(session=session, dataset=dataset, gt_collection_name="gt")
        connect_transport()

        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path="/fake/path/images",
            embed=False,
            annotation_source="gt",
            embed_annotations=False,
        )

        refreshed = evaluation_run_resolver.get_by_id(session=session, evaluation_id=run.id)
        assert refreshed is not None
        assert refreshed.stale_since is None

    @pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
    @pytest.mark.usefixtures("patch_collection", "assume_referenced_files_exist")
    def test_from_labelformat__second_run_with_new_annotated_image_marks_evaluation_run_stale(
        self,
        connect_transport: Callable[[], None],
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_labelformat(
            input_labels=_get_input_with_unannotated(
                unannotated_filenames=["empty.jpg"], annotated_filenames=[]
            ),
            images_path="/fake/path/images",
            embed=False,
            annotation_source="gt",
            embed_annotations=False,
        )
        session = db_manager.persistent_session()
        run = _create_evaluation_run(session=session, dataset=dataset, gt_collection_name="gt")
        connect_transport()

        dataset.add_samples_from_labelformat(
            input_labels=_get_input_with_unannotated(
                unannotated_filenames=["empty.jpg"], annotated_filenames=["dog.jpg"]
            ),
            images_path="/fake/path/images",
            embed=False,
            annotation_source="gt",
            embed_annotations=False,
        )

        refreshed = evaluation_run_resolver.get_by_id(session=session, evaluation_id=run.id)
        assert refreshed is not None
        assert refreshed.stale_since is not None

    def test_from_labelformat__limit(
        self,
        patch_collection: None,  # noqa: ARG002
        assume_referenced_files_exist: None,  # noqa: ARG002
    ) -> None:
        label_input = _get_input_multi()  # two images

        dataset = ImageDataset.create(name="test_dataset")
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path="/fake/path/images",
            limit=1,
        )

        assert len(list(dataset)) == 1

    @pytest.mark.parametrize("limit", [0, -1])
    def test_from_labelformat__invalid_limit(
        self,
        patch_collection: None,  # noqa: ARG002
        limit: int,
    ) -> None:
        dataset = ImageDataset.create(name="test_dataset")
        with pytest.raises(ValueError, match=r"limit must be greater than 0"):
            dataset.add_samples_from_labelformat(
                input_labels=_get_input(),
                images_path="/fake/path/images",
                limit=limit,
            )

    def test_from_labelformat__dont_embed(
        self,
        patch_collection: None,  # noqa: ARG002
        assume_referenced_files_exist: None,  # noqa: ARG002
    ) -> None:
        dataset_name = "test_dataset"
        image_folder_path = "/fake/path/images"
        label_input = _get_input(filename="image.jpg")

        dataset = ImageDataset.create(name=dataset_name)
        dataset.add_samples_from_labelformat(
            input_labels=label_input,
            images_path=image_folder_path,
            embed=False,
        )

        # Check that an embedding was not created
        samples = dataset.query().to_list()
        assert len(samples) == 1
        assert (
            count_sample_embeddings(
                session=db_manager.persistent_session(), sample_id=samples[0].sample_id
            )
            == 0
        )


def _get_input(
    filename: str = "image.jpg", with_confidence: bool = False
) -> LabelformatObjectDetectionInput:
    """Creates a LabelformatObjectDetectionInput for testing.

    Args:
        filename: The name of the image file.
        with_confidence: Whether to include confidence scores.

    Returns:
        A LabelformatObjectDetectionInput object for testing.
    """
    categories = [
        Category(id=0, name="cat"),
        Category(id=1, name="dog"),
        Category(id=2, name="cow"),
    ]
    image = Image(id=0, filename=filename, width=100, height=200)

    objects = [
        SingleObjectDetection(
            category=categories[1],
            box=BoundingBox(xmin=10.0, ymin=20.0, xmax=30.0, ymax=40.0),
            confidence=0.4 if with_confidence else None,
        ),
        SingleObjectDetection(
            category=categories[0],
            box=BoundingBox(xmin=50.0, ymin=60.0, xmax=70.0, ymax=80.0),
            confidence=0.8 if with_confidence else None,
        ),
    ]

    return LabelformatObjectDetectionInput(
        categories=categories,
        images=[image],
        labels=[ImageObjectDetection(image=image, objects=objects)],
    )


def _get_input_multi() -> LabelformatObjectDetectionInput:
    """Creates a LabelformatObjectDetectionInput for testing.

    Returns:
        A LabelformatObjectDetectionInput object for testing.
    """
    categories = [
        Category(id=0, name="cat"),
        Category(id=1, name="dog"),
    ]
    image1 = Image(id=0, filename="020.jpg", width=100, height=200)
    image2 = Image(id=1, filename="001.jpg", width=100, height=200)

    objects1 = [
        SingleObjectDetection(
            category=categories[0],
            box=BoundingBox(xmin=50.0, ymin=60.0, xmax=70.0, ymax=80.0),
            confidence=None,
        ),
    ]

    objects2 = [
        SingleObjectDetection(
            category=categories[1],
            box=BoundingBox(xmin=10.0, ymin=20.0, xmax=30.0, ymax=40.0),
            confidence=None,
        ),
    ]

    return LabelformatObjectDetectionInput(
        categories=categories,
        images=[image1, image2],
        labels=[
            ImageObjectDetection(image=image1, objects=objects1),
            ImageObjectDetection(image=image2, objects=objects2),
        ],
    )


def _get_input_with_unannotated(
    unannotated_filenames: list[str], annotated_filenames: list[str]
) -> LabelformatObjectDetectionInput:
    """Creates an input with images without annotations and images with one dog box each."""
    category = Category(id=0, name="dog")
    unannotated = [
        ImageObjectDetection(
            image=Image(id=index, filename=filename, width=100, height=200), objects=[]
        )
        for index, filename in enumerate(unannotated_filenames)
    ]
    annotated = [
        ImageObjectDetection(
            image=Image(
                id=len(unannotated_filenames) + index, filename=filename, width=100, height=200
            ),
            objects=[
                SingleObjectDetection(
                    category=category, box=BoundingBox(xmin=10.0, ymin=20.0, xmax=30.0, ymax=40.0)
                )
            ],
        )
        for index, filename in enumerate(annotated_filenames)
    ]
    labels = unannotated + annotated
    return LabelformatObjectDetectionInput(
        categories=[category],
        images=[label.image for label in labels],
        labels=labels,
    )


def _create_evaluation_run(
    session: Session, dataset: ImageDataset, gt_collection_name: str
) -> EvaluationRunTable:
    gt_collection_id = collection_resolver.get_by_name(
        session=session, name=gt_collection_name, parent_collection_id=dataset.collection_id
    )
    assert gt_collection_id is not None
    pred_collection = create_collection(
        session=session,
        sample_type=SampleType.ANNOTATION,
        parent_collection_id=dataset.collection_id,
    )
    return evaluation_run_resolver.create(
        session=session,
        evaluation_run_input=EvaluationRunCreate(
            name="run",
            gt_annotation_collection_id=gt_collection_id,
            pred_annotation_collection_id=pred_collection.collection_id,
            dataset_id=dataset.dataset_id,
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        ),
    )
