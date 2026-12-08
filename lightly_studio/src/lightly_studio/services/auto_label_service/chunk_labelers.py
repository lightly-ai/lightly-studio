"""Labelers that predict the annotations of a chunk of images for auto-labeling."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import Executor, Future
from dataclasses import dataclass
from uuid import UUID

from lightly_studio_serve.labeling import PredictedAnnotation

from lightly_studio.assisted_labeling import predicted_annotation_checks
from lightly_studio.assisted_labeling.labeling_model_runner import LabelingModelRunner
from lightly_studio.assisted_labeling.provider import (
    AssistedLabelingProvider,
    ProviderError,
    ProviderImage,
    SegmentationPrompt,
)
from lightly_studio.errors import NotFoundError
from lightly_studio.models.assisted_labeling import AnnotationPreviewBox
from lightly_studio.services.assisted_labeling_service import (
    run_provider,
    to_annotation_preview,
)
from lightly_studio.usage import usage_reporter

logger = logging.getLogger(__name__)

# One mask selects the single-object mode of the provider, which returns one object only
_MIN_MULTI_INSTANCE_MASKS = 2


@dataclass(frozen=True)
class AutoLabelAnnotation:
    """A predicted annotation that auto-labeling saves.

    Attributes:
        class_name: The annotation class.
        bbox: The bounding box in pixels.
        segmentation_mask: Full-image row-wise run-length encoding of the mask. None for
            a bounding box.
        score: The confidence score, if the model returns one.
    """

    class_name: str
    bbox: AnnotationPreviewBox
    segmentation_mask: list[int] | None
    score: float | None


ImageAnnotations = list[AutoLabelAnnotation] | None
"""The annotations of one image. None if the labeler failed for the image."""


class ModelChunkLabeler:
    """Labels images with a labeling model, one model call for each chunk."""

    def __init__(
        self, runner: LabelingModelRunner, threshold: float, class_names: Sequence[str] | None
    ) -> None:
        """Create the labeler.

        Args:
            runner: The runner of the labeling model.
            threshold: Minimum confidence score of an annotation.
            class_names: Annotation classes to keep. None keeps all classes.
        """
        self._runner = runner
        self._threshold = threshold
        self._class_names = None if class_names is None else frozenset(class_names)

    def label(self, images: Sequence[ProviderImage]) -> list[ImageAnnotations]:
        """Return the annotations of each image, in the order of `images`.

        If the batch fails, labels each image alone, so one bad image fails only itself.

        Raises:
            ProviderUnavailableError: If the model cannot run now.
        """
        try:
            predictions = self._runner.predict_batch(images=list(images), threshold=self._threshold)
        except (ProviderError, NotFoundError):
            logger.warning("The batch of %d images failed. Label each image alone.", len(images))
            return [self._label_one(image=image) for image in images]
        return [
            self._to_annotations(predictions=image_predictions, image=image)
            for image_predictions, image in zip(predictions, images)
        ]

    def _label_one(self, image: ProviderImage) -> ImageAnnotations:
        try:
            [predictions] = self._runner.predict_batch(images=[image], threshold=self._threshold)
        except (ProviderError, NotFoundError):
            logger.exception("The labeling model failed for sample %s.", image.sample_id)
            return None
        return self._to_annotations(predictions=predictions, image=image)

    def _to_annotations(
        self, predictions: list[PredictedAnnotation], image: ProviderImage
    ) -> ImageAnnotations:
        try:
            predicted_annotation_checks.check_predictions(
                predictions=predictions,
                task=self._runner.task,
                class_names=self._runner.class_names,
                width=image.width,
                height=image.height,
            )
        except ProviderError:
            logger.exception(
                "The labeling model predicted invalid annotations for sample %s.", image.sample_id
            )
            return None
        annotations = []
        for prediction in predictions:
            if not self._is_kept(prediction=prediction):
                continue
            preview = to_annotation_preview.to_model_preview(
                prediction=prediction, width=image.width, height=image.height
            )
            if preview is None:
                continue
            annotations.append(
                AutoLabelAnnotation(
                    class_name=preview.class_name,
                    bbox=preview.bbox,
                    segmentation_mask=preview.segmentation_mask,
                    score=preview.score,
                )
            )
        return annotations

    def _is_kept(self, prediction: PredictedAnnotation) -> bool:
        is_above_threshold = prediction.score >= self._threshold
        is_selected_class = self._class_names is None or prediction.class_name in self._class_names
        return is_above_threshold and is_selected_class


class Sam3ChunkLabeler:
    """Labels images with SAM3, one provider call for each image and text prompt."""

    def __init__(  # noqa: PLR0913
        self,
        provider: AssistedLabelingProvider,
        executor: Executor,
        collection_id: UUID,
        prompts: Sequence[str],
        threshold: float,
        max_instances: int,
        boxes_only: bool,
    ) -> None:
        """Create the labeler.

        Args:
            provider: The SAM3 provider.
            executor: Runs the provider calls in parallel.
            collection_id: The collection of the images, for the usage report.
            prompts: The text prompts. Each prompt is the annotation class of its results.
            threshold: Minimum confidence score of an annotation.
            max_instances: Maximum number of annotations for each prompt and image.
            boxes_only: True drops the masks and keeps the bounding boxes.
        """
        self._provider = provider
        self._executor = executor
        self._collection_id = collection_id
        self._prompts = list(prompts)
        self._threshold = threshold
        self._max_instances = max_instances
        self._boxes_only = boxes_only

    def label(self, images: Sequence[ProviderImage]) -> list[ImageAnnotations]:
        """Return the annotations of each image, in the order of `images`.

        An image fails if one of its prompts fails.

        Raises:
            ProviderUnavailableError: If the provider is not configured.
        """
        futures_per_image = [
            [self._executor.submit(self._segment, image, prompt) for prompt in self._prompts]
            for image in images
        ]
        return [_merge_prompt_results(futures=futures) for futures in futures_per_image]

    def _segment(self, image: ProviderImage, prompt: str) -> ImageAnnotations:
        segmentation_prompt = SegmentationPrompt(
            points=[],
            boxes=[],
            text=prompt,
            max_masks=max(self._max_instances, _MIN_MULTI_INSTANCE_MASKS),
        )
        try:
            predictions = run_provider.segment(
                provider=self._provider,
                image=image,
                prompt=segmentation_prompt,
                operation=run_provider.OPERATION_AUTO_LABEL,
                collection_id=self._collection_id,
                user_email=None,
                mode=usage_reporter.UsageMode.BATCH,
            )
            previews = to_annotation_preview.to_sorted_annotation_previews(
                predictions=predictions, width=image.width, height=image.height
            )
        except (ProviderError, NotFoundError):
            logger.exception("SAM3 failed for sample %s and prompt %r.", image.sample_id, prompt)
            return None
        kept_previews = [
            preview
            for preview in previews
            if preview.score is None or preview.score >= self._threshold
        ]
        return [
            AutoLabelAnnotation(
                class_name=prompt,
                bbox=preview.bbox,
                segmentation_mask=None if self._boxes_only else preview.segmentation_mask,
                score=preview.score,
            )
            for preview in kept_previews[: self._max_instances]
        ]


def _merge_prompt_results(futures: Sequence[Future[ImageAnnotations]]) -> ImageAnnotations:
    results = [future.result() for future in futures]
    if any(result is None for result in results):
        return None
    return [annotation for result in results if result is not None for annotation in result]
