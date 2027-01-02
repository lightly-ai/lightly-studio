from __future__ import annotations

from collections.abc import Callable, Sequence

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
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.core.image import add_images
from lightly_studio.database import db_manager
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import (
    EvaluationRunCreate,
    EvaluationRunTable,
    EvaluationTaskType,
)
from lightly_studio.resolvers import collection_resolver, evaluation_run_resolver
from tests.helpers_resolvers import create_collection

IMAGE_WIDTH = 100
IMAGE_HEIGHT = 200


@pytest.fixture
def assume_referenced_files_exist(mocker: MockerFixture) -> None:
    mocker.patch.object(add_images, "_file_exists", return_value=True)


@pytest.mark.parametrize("connect_transport", ["local", "remote"], indirect=True)
@pytest.mark.usefixtures("patch_collection", "assume_referenced_files_exist")
def test_from_labelformat__second_run_keeps_evaluation_run_current(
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


def _get_input_with_unannotated(
    unannotated_filenames: Sequence[str], annotated_filenames: Sequence[str]
) -> LabelformatObjectDetectionInput:
    """Creates an input with images without annotations and images with one dog box each."""
    category = Category(id=0, name="dog")
    unannotated = [
        ImageObjectDetection(
            image=Image(id=index, filename=filename, width=IMAGE_WIDTH, height=IMAGE_HEIGHT),
            objects=[],
        )
        for index, filename in enumerate(unannotated_filenames)
    ]
    annotated = [
        ImageObjectDetection(
            image=Image(
                id=len(unannotated_filenames) + index,
                filename=filename,
                width=IMAGE_WIDTH,
                height=IMAGE_HEIGHT,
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
