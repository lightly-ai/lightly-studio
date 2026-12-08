from __future__ import annotations

import contextlib
from collections.abc import Generator
from pathlib import Path
from uuid import UUID

import numpy as np
import pytest
from lightly_studio_serve.labeling import ModelTask, PredictedAnnotation
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.assisted_labeling import fal_sam3_provider, labeling_model_registry
from lightly_studio.assisted_labeling.labeling_model_registry import LabelingModelRegistry
from lightly_studio.assisted_labeling.provider import Prediction, ProviderError
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable, AnnotationType
from lightly_studio.models.auto_label import (
    AutoLabelEstimate,
    AutoLabelResult,
    ModelLabeler,
    Sam3Labeler,
)
from lightly_studio.models.auto_label_request import AutoLabelRequest
from lightly_studio.resolvers import annotation_resolver
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from lightly_studio.services import auto_label_service
from tests.assisted_labeling import helpers
from tests.assisted_labeling.helpers import StubLabelingModel
from tests.helpers_resolvers import create_collection, create_image
from tests.services.assisted_labeling_service.helpers import StubProvider

WIDTH = 4
HEIGHT = 2


@pytest.fixture
def shared_session(db_session: Session, mocker: MockerFixture) -> None:
    """Make the sessions of the service use the test session.

    The DuckDB test engine has one connection, which cannot host two sessions at once.
    """

    @contextlib.contextmanager
    def session_override() -> Generator[Session, None, None]:
        yield db_session

    mocker.patch.object(db_manager, "session", session_override)


@pytest.fixture
def model_registry(mocker: MockerFixture) -> LabelingModelRegistry:
    registry = LabelingModelRegistry()
    mocker.patch.object(labeling_model_registry, "_registry", registry)
    return registry


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__model(
    db_session: Session, tmp_path: Path, model_registry: LabelingModelRegistry
) -> None:
    collection_id, sample_ids = _create_images(session=db_session, tmp_path=tmp_path, count=2)
    model_registry.register(
        model=StubLabelingModel(
            model_id="detector",
            class_names=["cat", "dog"],
            predictions=[
                PredictedAnnotation(class_name="cat", box=(0.0, 0.0, 2.0, 1.0), score=0.75),
                PredictedAnnotation(class_name="dog", box=(0.0, 0.0, 4.0, 2.0), score=0.25),
            ],
        )
    )
    progress: list[tuple[int, int]] = []

    result = auto_label_service.run_auto_label(
        request=AutoLabelRequest(
            collection_id=collection_id,
            annotation_source="detector",
            labeler=ModelLabeler(model_id="detector", threshold=0.5),
        ),
        report_progress=lambda current, total: progress.append((current, total)),
    )

    assert result == AutoLabelResult(
        labeled_samples=2, failed_samples=0, skipped_samples=0, created_annotations=2
    )
    assert progress == [(0, 2), (2, 2)]
    annotations = _get_annotations(
        session=db_session, collection_id=collection_id, annotation_source="detector"
    )
    assert sorted(
        (a.parent_sample_id, a.annotation_label.annotation_label_name, a.confidence)
        for a in annotations
    ) == sorted((sample_id, "cat", 0.75) for sample_id in sample_ids)
    assert {a.annotation_type for a in annotations} == {AnnotationType.OBJECT_DETECTION}


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__model_class_names(
    db_session: Session, tmp_path: Path, model_registry: LabelingModelRegistry
) -> None:
    collection_id, _ = _create_images(session=db_session, tmp_path=tmp_path, count=1)
    model_registry.register(
        model=StubLabelingModel(
            model_id="detector",
            class_names=["cat", "dog"],
            predictions=[
                PredictedAnnotation(class_name="cat", box=(0.0, 0.0, 2.0, 1.0), score=0.9),
                PredictedAnnotation(class_name="dog", box=(0.0, 0.0, 4.0, 2.0), score=0.9),
            ],
        )
    )

    auto_label_service.run_auto_label(
        request=AutoLabelRequest(
            collection_id=collection_id,
            annotation_source="detector",
            labeler=ModelLabeler(model_id="detector", threshold=0.5, class_names=["dog"]),
        ),
        report_progress=_ignore_progress,
    )

    annotations = _get_annotations(
        session=db_session, collection_id=collection_id, annotation_source="detector"
    )
    assert [a.annotation_label.annotation_label_name for a in annotations] == ["dog"]


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__skips_covered_samples_of_same_source(
    db_session: Session, tmp_path: Path, model_registry: LabelingModelRegistry
) -> None:
    collection_id, sample_ids = _create_images(session=db_session, tmp_path=tmp_path, count=2)
    model = StubLabelingModel(model_id="detector", class_names=["cat"])
    model_registry.register(model=model)
    _run_model(collection_id=collection_id, annotation_source="first", sample_ids=sample_ids[:1])

    same_source = _run_model(collection_id=collection_id, annotation_source="first")
    new_source = _run_model(collection_id=collection_id, annotation_source="second")

    assert (same_source.labeled_samples, same_source.skipped_samples) == (1, 1)
    assert (new_source.labeled_samples, new_source.skipped_samples) == (2, 0)
    assert len(model.images) == 4


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__sam3(db_session: Session, tmp_path: Path, mocker: MockerFixture) -> None:
    collection_id, [sample_id] = _create_images(session=db_session, tmp_path=tmp_path, count=1)
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[0, 1:3] = True
    provider = StubProvider(
        predictions=[Prediction(mask=mask, score=0.8), Prediction(mask=mask, score=0.2)]
    )
    mocker.patch.object(fal_sam3_provider, "get_provider", return_value=provider)

    result = auto_label_service.run_auto_label(
        request=AutoLabelRequest(
            collection_id=collection_id,
            annotation_source="sam3",
            labeler=Sam3Labeler(prompts=["cat", "dog"], threshold=0.5, max_instances=4),
        ),
        report_progress=_ignore_progress,
    )

    assert result.created_annotations == 2
    assert sorted(prompt.text or "" for prompt in provider.prompts) == ["cat", "dog"]
    assert {prompt.max_masks for prompt in provider.prompts} == {4}
    annotations = _get_annotations(
        session=db_session, collection_id=collection_id, annotation_source="sam3"
    )
    assert sorted(
        (a.parent_sample_id, a.annotation_label.annotation_label_name, a.annotation_type)
        for a in annotations
    ) == [
        (sample_id, "cat", AnnotationType.SEGMENTATION_MASK),
        (sample_id, "dog", AnnotationType.SEGMENTATION_MASK),
    ]


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__sam3_boxes_only(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    collection_id, _ = _create_images(session=db_session, tmp_path=tmp_path, count=1)
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[0, 1:3] = True
    provider = StubProvider(predictions=[Prediction(mask=mask, score=0.8)])
    mocker.patch.object(fal_sam3_provider, "get_provider", return_value=provider)

    auto_label_service.run_auto_label(
        request=AutoLabelRequest(
            collection_id=collection_id,
            annotation_source="sam3",
            labeler=Sam3Labeler(prompts=["cat"], threshold=0.5, boxes_only=True),
        ),
        report_progress=_ignore_progress,
    )

    [annotation] = _get_annotations(
        session=db_session, collection_id=collection_id, annotation_source="sam3"
    )
    assert annotation.annotation_type == AnnotationType.OBJECT_DETECTION
    assert annotation.object_detection_details is not None
    assert (
        annotation.object_detection_details.x,
        annotation.object_detection_details.y,
        annotation.object_detection_details.width,
        annotation.object_detection_details.height,
    ) == (1, 0, 2, 1)


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__failed_samples_stay_uncovered(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    collection_id, _ = _create_images(session=db_session, tmp_path=tmp_path, count=2)
    provider = StubProvider(error=ProviderError("SAM3 failed."))
    mocker.patch.object(fal_sam3_provider, "get_provider", return_value=provider)
    request = AutoLabelRequest(
        collection_id=collection_id,
        annotation_source="sam3",
        labeler=Sam3Labeler(prompts=["cat"]),
    )

    result = auto_label_service.run_auto_label(request=request, report_progress=_ignore_progress)

    assert result == AutoLabelResult(
        labeled_samples=0, failed_samples=2, skipped_samples=0, created_annotations=0
    )
    estimate = auto_label_service.estimate_auto_label(session=db_session, request=request)
    assert estimate.samples_to_label == 2


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__relabel_replaces_annotations_of_source(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    collection_id, [sample_id] = _create_images(session=db_session, tmp_path=tmp_path, count=1)
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[0, 1:3] = True
    provider = StubProvider(predictions=[Prediction(mask=mask, score=0.75)])
    mocker.patch.object(fal_sam3_provider, "get_provider", return_value=provider)
    _run_sam3(collection_id=collection_id, prompts=["cat", "dog"], relabel=False)

    result = _run_sam3(collection_id=collection_id, prompts=["bird"], relabel=True)

    assert result == AutoLabelResult(
        labeled_samples=1, failed_samples=0, skipped_samples=0, created_annotations=1
    )
    annotations = _get_annotations(
        session=db_session, collection_id=collection_id, annotation_source="sam3"
    )
    assert [
        (a.parent_sample_id, a.annotation_label.annotation_label_name) for a in annotations
    ] == [(sample_id, "bird")]


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__relabel_keeps_annotations_of_failed_samples(
    db_session: Session, tmp_path: Path, mocker: MockerFixture
) -> None:
    collection_id, _ = _create_images(session=db_session, tmp_path=tmp_path, count=1)
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[0, 1:3] = True
    mocker.patch.object(
        fal_sam3_provider,
        "get_provider",
        return_value=StubProvider(predictions=[Prediction(mask=mask, score=0.75)]),
    )
    _run_sam3(collection_id=collection_id, prompts=["cat"], relabel=False)
    mocker.patch.object(
        fal_sam3_provider,
        "get_provider",
        return_value=StubProvider(error=ProviderError("SAM3 failed.")),
    )

    result = _run_sam3(collection_id=collection_id, prompts=["bird"], relabel=True)

    assert result.failed_samples == 1
    annotations = _get_annotations(
        session=db_session, collection_id=collection_id, annotation_source="sam3"
    )
    assert [a.annotation_label.annotation_label_name for a in annotations] == ["cat"]


@pytest.mark.usefixtures("shared_session")
@pytest.mark.parametrize(("relabel", "samples_to_label"), [(False, 1), (True, 2)])
def test_estimate_auto_label__covered_samples(
    db_session: Session,
    tmp_path: Path,
    model_registry: LabelingModelRegistry,
    relabel: bool,
    samples_to_label: int,
) -> None:
    collection_id, sample_ids = _create_images(session=db_session, tmp_path=tmp_path, count=2)
    model_registry.register(model=StubLabelingModel(model_id="detector", class_names=["cat"]))
    _run_model(collection_id=collection_id, annotation_source="detector", sample_ids=sample_ids[:1])

    estimate = auto_label_service.estimate_auto_label(
        session=db_session,
        request=AutoLabelRequest(
            collection_id=collection_id,
            annotation_source="detector",
            labeler=ModelLabeler(model_id="detector"),
            relabel=relabel,
        ),
    )

    assert estimate == AutoLabelEstimate(
        matched_samples=2, covered_samples=1, samples_to_label=samples_to_label
    )


@pytest.mark.usefixtures("shared_session")
def test_run_auto_label__model_task_instance_segmentation(
    db_session: Session, tmp_path: Path, model_registry: LabelingModelRegistry
) -> None:
    collection_id, _ = _create_images(session=db_session, tmp_path=tmp_path, count=1)
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.bool_)
    mask[1, 0:2] = True
    model_registry.register(
        model=StubLabelingModel(
            model_id="segmenter",
            task=ModelTask.INSTANCE_SEGMENTATION,
            class_names=["cat"],
            predictions=[
                PredictedAnnotation(
                    class_name="cat", box=(0.0, 1.0, 2.0, 2.0), score=0.9, mask=mask
                )
            ],
        )
    )

    _run_model(collection_id=collection_id, annotation_source="seg", model_id="segmenter")

    [annotation] = _get_annotations(
        session=db_session, collection_id=collection_id, annotation_source="seg"
    )
    assert annotation.annotation_type == AnnotationType.SEGMENTATION_MASK


def _create_images(session: Session, tmp_path: Path, count: int) -> tuple[UUID, list[UUID]]:
    collection = create_collection(session=session)
    sample_ids = []
    for index in range(count):
        file_path = tmp_path / f"image_{index}.png"
        file_path.write_bytes(helpers.png_bytes(width=WIDTH, height=HEIGHT))
        image = create_image(
            session=session,
            collection_id=collection.collection_id,
            file_path_abs=str(file_path),
            width=WIDTH,
            height=HEIGHT,
        )
        sample_ids.append(image.sample_id)
    session.commit()
    return collection.collection_id, sample_ids


def _run_model(
    collection_id: UUID,
    annotation_source: str,
    sample_ids: list[UUID] | None = None,
    model_id: str = "detector",
) -> AutoLabelResult:
    return auto_label_service.run_auto_label(
        request=AutoLabelRequest(
            collection_id=collection_id,
            context_filter=None if sample_ids is None else SampleFilter(sample_ids=sample_ids),
            annotation_source=annotation_source,
            labeler=ModelLabeler(model_id=model_id, threshold=0.5),
        ),
        report_progress=_ignore_progress,
    )


def _run_sam3(collection_id: UUID, prompts: list[str], relabel: bool) -> AutoLabelResult:
    return auto_label_service.run_auto_label(
        request=AutoLabelRequest(
            collection_id=collection_id,
            annotation_source="sam3",
            labeler=Sam3Labeler(prompts=prompts, threshold=0.5),
            relabel=relabel,
        ),
        report_progress=_ignore_progress,
    )


def _get_annotations(
    session: Session, collection_id: UUID, annotation_source: str
) -> list[AnnotationBaseTable]:
    session.expire_all()
    return list(
        annotation_resolver.get_all_by_collection_name(
            session=session, collection_name=annotation_source, parent_collection_id=collection_id
        ).annotations
    )


def _ignore_progress(current: int, total: int) -> None:
    pass
