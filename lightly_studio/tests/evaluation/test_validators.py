"""Tests for evaluation validators."""

from __future__ import annotations

import uuid

import pytest
from pytest_mock import MockerFixture

from lightly_studio.core.image.image_dataset import ImageDataset
from lightly_studio.database import db_manager
from lightly_studio.evaluation import validators
from lightly_studio.models.annotation.annotation_base import AnnotationType
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import EvaluationTaskType
from lightly_studio.resolvers import collection_resolver
from tests.helpers_resolvers import create_annotation, create_annotation_label, create_image


def test_validate_different_annotation_sources__passes() -> None:
    validators.validate_different_annotation_sources(
        gt_annotation_source="gt", pred_annotation_source="pred"
    )


def test_validate_different_annotation_sources__raises_for_same_source() -> None:
    with pytest.raises(ValueError, match=r"must be different, got 'gt' for both\.$"):
        validators.validate_different_annotation_sources(
            gt_annotation_source="gt", pred_annotation_source="gt"
        )


@pytest.mark.parametrize(
    ("task_type", "expected_types"),
    [
        (
            EvaluationTaskType.INSTANCE_SEGMENTATION,
            frozenset({AnnotationType.SEGMENTATION_MASK, AnnotationType.POLYGON}),
        ),
        (
            EvaluationTaskType.SEMANTIC_SEGMENTATION,
            frozenset({AnnotationType.SEGMENTATION_MASK, AnnotationType.POLYGON}),
        ),
        (
            EvaluationTaskType.OBJECT_DETECTION,
            frozenset({AnnotationType.OBJECT_DETECTION}),
        ),
        (
            EvaluationTaskType.CLASSIFICATION,
            frozenset({AnnotationType.CLASSIFICATION}),
        ),
    ],
)
def test_get_annotation_types_for_task(
    task_type: EvaluationTaskType, expected_types: frozenset[AnnotationType]
) -> None:
    assert validators.get_annotation_types_for_task(task_type=task_type) == expected_types


def test_validate_annotation_types__passes_for_empty_collection() -> None:
    validators._validate_annotation_types(
        annotation_types=[],
        collection_name="predictions",
        expected_types=frozenset({AnnotationType.OBJECT_DETECTION}),
    )


def test_validate_annotation_types__passes_when_all_annotations_match() -> None:
    validators._validate_annotation_types(
        annotation_types=[AnnotationType.OBJECT_DETECTION.value],
        collection_name="predictions",
        expected_types=frozenset({AnnotationType.OBJECT_DETECTION}),
    )


def test_validate_annotation_types__raises_on_type_mismatch() -> None:
    with pytest.raises(
        ValueError,
        match="Annotation source 'predictions' contains annotations of types other than "
        "'object_detection'",
    ):
        validators._validate_annotation_types(
            annotation_types=[
                AnnotationType.CLASSIFICATION.value,
                AnnotationType.OBJECT_DETECTION.value,
            ],
            collection_name="predictions",
            expected_types=frozenset({AnnotationType.OBJECT_DETECTION}),
        )


def test__validate_annotation_collection__raises_when_collection_not_found(
    patch_collection: None,  # noqa: ARG001
) -> None:
    missing_id = uuid.uuid4()
    with pytest.raises(ValueError, match=str(missing_id)):
        validators._validate_annotation_collection(
            session=db_manager.persistent_session(), collection_id=missing_id
        )


def test__validate_annotation_collection__raises_on_wrong_sample_type(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    image_collection_id = collection_resolver.get_or_create_child_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_type=SampleType.IMAGE,
        name="images",
    )
    with pytest.raises(ValueError, match="annotation"):
        validators._validate_annotation_collection(
            session=db_manager.persistent_session(), collection_id=image_collection_id
        )


def test__validate_annotation_collection__passes_for_annotation_collection(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    annotation_collection_id = collection_resolver.get_or_create_child_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
        name="gt",
    )
    validators._validate_annotation_collection(
        session=db_manager.persistent_session(), collection_id=annotation_collection_id
    )


def test_resolve_and_validate_collection__passes(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    collection_resolver.get_or_create_child_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_type=SampleType.ANNOTATION,
        name="gt",
    )
    collection_id = validators.resolve_and_validate_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        collection_name="gt",
        task_type=EvaluationTaskType.OBJECT_DETECTION,
    )
    assert collection_id is not None


def test_resolve_and_validate_collection__raises_on_type_mismatch(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.CLASSIFICATION,
        annotation_collection_name="gt",
    )
    with pytest.raises(ValueError, match="object_detection"):
        validators.resolve_and_validate_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            collection_name="gt",
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        )


def test_resolve_and_validate_collection__raises_when_not_found(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    with pytest.raises(ValueError, match="'gt'"):
        validators.resolve_and_validate_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            collection_name="gt",
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        )


def test_resolve_and_validate_collection__raises_when_wrong_sample_type(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    collection_resolver.get_or_create_child_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_type=SampleType.IMAGE,
        name="gt",
    )
    with pytest.raises(ValueError, match="annotation"):
        validators.resolve_and_validate_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            collection_name="gt",
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        )


def test_resolve_and_validate_collection__raises_on_unsupported_task_type(
    patch_collection: None,  # noqa: ARG001
    mocker: MockerFixture,
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    unsupported_task_type = mocker.MagicMock(spec=EvaluationTaskType)
    with pytest.raises(ValueError, match="Unsupported evaluation task type"):
        validators.resolve_and_validate_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            collection_name="gt",
            task_type=unsupported_task_type,
        )


_SEGMENTATION_TASK_TYPES = [
    EvaluationTaskType.INSTANCE_SEGMENTATION,
    EvaluationTaskType.SEMANTIC_SEGMENTATION,
]


@pytest.mark.parametrize("task_type", _SEGMENTATION_TASK_TYPES)
def test_resolve_and_validate_collection__polygon_source(
    patch_collection: None,  # noqa: ARG001
    task_type: EvaluationTaskType,
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    annotation = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        annotation_collection_name="gt",
        polygons=[[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]],
    )
    collection_id = validators.resolve_and_validate_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        collection_name="gt",
        task_type=task_type,
    )
    assert collection_id == annotation.sample.collection_id


@pytest.mark.parametrize("task_type", _SEGMENTATION_TASK_TYPES)
@pytest.mark.usefixtures("patch_collection")
def test_resolve_and_validate_collection__mixed_source(
    task_type: EvaluationTaskType,
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        annotation_collection_name="gt",
        polygons=[[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]],
    )
    annotation = create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_collection_name="gt",
        annotation_data={"segmentation_mask": [0, 1, 1, 0]},
    )
    collection_id = validators.resolve_and_validate_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        collection_name="gt",
        task_type=task_type,
    )
    assert collection_id == annotation.sample.collection_id


@pytest.mark.usefixtures("patch_collection")
def test_resolve_and_validate_collection__rejects_polygon_for_object_detection() -> None:
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.POLYGON,
        annotation_collection_name="gt",
        polygons=[[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]],
    )
    with pytest.raises(ValueError, match="'object_detection'"):
        validators.resolve_and_validate_collection(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            collection_name="gt",
            task_type=EvaluationTaskType.OBJECT_DETECTION,
        )


def test_resolve_and_validate_collection__masks_only_still_ok(
    patch_collection: None,  # noqa: ARG001
) -> None:
    dataset = ImageDataset.create(name="test_dataset")
    label = create_annotation_label(
        session=db_manager.persistent_session(), root_collection_id=dataset.collection_id
    )
    image = create_image(
        session=db_manager.persistent_session(), collection_id=dataset.collection_id
    )
    create_annotation(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=AnnotationType.SEGMENTATION_MASK,
        annotation_collection_name="gt",
        annotation_data={"segmentation_mask": [0, 1, 1, 0]},
    )
    collection_id = validators.resolve_and_validate_collection(
        session=db_manager.persistent_session(),
        collection_id=dataset.collection_id,
        collection_name="gt",
        task_type=EvaluationTaskType.INSTANCE_SEGMENTATION,
    )
    assert collection_id is not None
