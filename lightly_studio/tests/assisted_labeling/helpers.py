"""Helpers for the assisted labeling tests."""

from __future__ import annotations

import io
from collections.abc import Sequence
from uuid import UUID

from fastapi.testclient import TestClient
from lightly_studio_serve import server
from lightly_studio_serve.labeling import LabelingModel, ModelTask, PredictedAnnotation
from PIL import Image as PILImage
from PIL.Image import Image
from pytest_mock import MockerFixture

from lightly_studio.assisted_labeling.provider import (
    BoxPrompt,
    PointPrompt,
    ProviderImage,
    SegmentationPrompt,
)
from lightly_studio.embed.remote import connection

DEFAULT_SAMPLE_ID = UUID(int=1)


def make_image(
    width: int,
    height: int,
    sample_id: UUID = DEFAULT_SAMPLE_ID,
    file_name: str = "image.jpg",
    data: bytes = b"image-bytes",
) -> ProviderImage:
    return ProviderImage(
        sample_id=sample_id,
        width=width,
        height=height,
        file_name=file_name,
        read_bytes=lambda: data,
    )


def make_prompt(
    points: list[PointPrompt] | None = None,
    boxes: list[BoxPrompt] | None = None,
    text: str | None = None,
    max_masks: int = 1,
) -> SegmentationPrompt:
    return SegmentationPrompt(
        points=points or [],
        boxes=boxes or [],
        text=text,
        max_masks=max_masks,
    )


class StubLabelingModel(LabelingModel):
    """A labeling model that records its inputs, then returns fixed predictions or raises."""

    def __init__(
        self,
        model_id: str,
        task: ModelTask = ModelTask.OBJECT_DETECTION,
        class_names: Sequence[str] = (),
        predictions: Sequence[PredictedAnnotation] = (),
        error: Exception | None = None,
    ) -> None:
        self._model_id = model_id
        self._task = task
        self._class_names = list(class_names)
        self._predictions = list(predictions)
        self._error = error
        self.is_ready = True
        self.images: list[Image] = []
        self.thresholds: list[float] = []

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def task(self) -> ModelTask:
        return self._task

    @property
    def class_names(self) -> list[str]:
        return self._class_names

    @property
    def ready(self) -> bool:
        return self.is_ready

    def predict(
        self,
        image: Image,
        threshold: float,
    ) -> list[PredictedAnnotation]:
        self.images.append(image)
        self.thresholds.append(threshold)
        if self._error is not None:
            raise self._error
        return self._predictions


class ReadyOnSecondReadModel(StubLabelingModel):
    """A labeling model that finishes loading right after the first read of `ready`."""

    def __init__(self, model_id: str) -> None:
        super().__init__(model_id=model_id)
        self.ready_reads = 0

    @property
    def ready(self) -> bool:
        self.ready_reads += 1
        return self.ready_reads > 1


def png_bytes(width: int, height: int) -> bytes:
    """Return the content of a black PNG file of the size."""
    buffer = io.BytesIO()
    PILImage.new(mode="RGB", size=(width, height)).save(buffer, format="PNG")
    return buffer.getvalue()


def serve_labeling_model(mocker: MockerFixture, model: LabelingModel, api_key: str | None) -> None:
    """Serve ``model`` to every client that ``connection.build_client`` opens."""
    mocker.patch.object(
        connection,
        "build_client",
        side_effect=lambda url: TestClient(
            server.create_app(labeling_model=model, api_key=api_key),
            base_url=url,
            follow_redirects=False,
        ),
    )
