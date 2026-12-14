from __future__ import annotations

import io
import uuid

import numpy as np
from PIL import Image

from lightly_studio.assisted_labeling.provider import BoxPrompt, Prediction, ProviderImage
from lightly_studio.models.assisted_labeling import (
    AnnotationBox,
    AnnotationPreviewBox,
    InstancesAnnotationRequest,
)
from lightly_studio.services import assisted_labeling_service
from lightly_studio.services.assisted_labeling_service import search_area
from tests.assisted_labeling import helpers
from tests.services.assisted_labeling_service.helpers import StubProvider


def test_create_instances_preview__text() -> None:
    provider = StubProvider(
        predictions=[
            _prediction(x=0, score=0.5),
            _prediction(x=2, score=0.9),
        ]
    )
    image = helpers.make_image(width=4, height=2)

    response = assisted_labeling_service.create_instances_preview(
        user_email=None,
        provider=provider,
        image=image,
        request=_request(image=image, text_prompt="dog", max_instances=2),
    )

    (prompt,) = provider.prompts
    assert prompt.text == "dog"
    assert prompt.max_masks == 2
    assert prompt.points == []
    assert prompt.boxes == []
    assert [prediction.bbox for prediction in response.predictions] == [
        AnnotationPreviewBox(x=2, y=0, width=1, height=1),
        AnnotationPreviewBox(x=0, y=0, width=1, height=1),
    ]
    assert [prediction.score for prediction in response.predictions] == [0.9, 0.5]


def test_create_instances_preview__boxes() -> None:
    provider = StubProvider()
    image = helpers.make_image(width=100, height=50)

    assisted_labeling_service.create_instances_preview(
        user_email=None,
        provider=provider,
        image=image,
        request=_request(
            image=image,
            text_prompt="dog",
            boxes=[AnnotationBox(x=0.1, y=0.2, width=0.4, height=0.6)],
            max_instances=10,
        ),
    )

    (prompt,) = provider.prompts
    assert prompt.boxes == [BoxPrompt(x_min=10, y_min=10, x_max=50, y_max=40)]
    assert prompt.text == "dog"
    assert prompt.points == []
    assert prompt.max_masks == 10


def test_create_instances_preview__max_instances() -> None:
    provider = StubProvider(
        predictions=[
            _prediction(x=0, score=0.9),
            _prediction(x=1, score=0.8),
            _prediction(x=2, score=0.7),
        ]
    )
    image = helpers.make_image(width=4, height=2)

    response = assisted_labeling_service.create_instances_preview(
        user_email=None,
        provider=provider,
        image=image,
        request=_request(image=image, text_prompt="dog", max_instances=2),
    )

    assert [prediction.score for prediction in response.predictions] == [0.9, 0.8]


def test_create_instances_preview__single_instance() -> None:
    provider = StubProvider(
        predictions=[
            _prediction(x=0, score=0.8),
            _prediction(x=1, score=0.9),
        ]
    )
    image = helpers.make_image(width=4, height=2)

    response = assisted_labeling_service.create_instances_preview(
        user_email=None,
        provider=provider,
        image=image,
        request=_request(
            image=image,
            text_prompt="dog",
            boxes=[
                AnnotationBox(x=0.0, y=0.0, width=0.25, height=0.5),
                AnnotationBox(x=0.25, y=0.0, width=0.25, height=0.5),
            ],
            max_instances=1,
        ),
    )

    (prompt,) = provider.prompts
    assert prompt.max_masks == 2
    assert [prediction.score for prediction in response.predictions] == [0.9]


def test_create_instances_preview__search_area() -> None:
    image = helpers.make_image(width=8, height=4)
    request = _request(image=image, text_prompt="cow").model_copy(
        update={"search_area": AnnotationBox(x=0.5, y=0.5, width=0.5, height=0.5)}
    )
    response = assisted_labeling_service.create_instances_preview(
        user_email=None,
        provider=StubProvider(predictions=[_prediction(x=1, score=0.9)]),
        image=image,
        request=request,
    )
    (preview,) = response.predictions
    assert preview.bbox == AnnotationPreviewBox(x=5, y=2, width=1, height=1)
    assert preview.segmentation_mask == [21, 1, 10]


def test_search_area__crops_requested_pixels_and_uses_a_separate_cache_key() -> None:
    source = Image.new("RGB", (4, 2))
    source.putpixel((2, 1), (255, 0, 0))
    buffer = io.BytesIO()
    source.save(buffer, format="PNG")
    image = helpers.make_image(width=4, height=2, data=buffer.getvalue())
    area = BoxPrompt(x_min=2, y_min=1, x_max=4, y_max=2)
    cropped = search_area.crop(image=image, area=area)
    with Image.open(io.BytesIO(cropped.read_bytes())) as decoded:
        assert decoded.size == (2, 1)
        assert decoded.getpixel((0, 0)) == (255, 0, 0)
    assert cropped.sample_id == image.sample_id
    assert cropped.cache_id != image.sample_id
    assert cropped.cache_id == search_area.crop(image=image, area=area).cache_id
    other_area = BoxPrompt(x_min=1, y_min=0, x_max=3, y_max=1)
    assert cropped.cache_id != search_area.crop(image=image, area=other_area).cache_id


def _prediction(x: int, score: float) -> Prediction:
    # A single pixel at (x, 0) of a 4x2 image.
    mask = np.zeros((2, 4), dtype=np.bool_)
    mask[0, x] = True
    return Prediction(mask=mask, score=score)


def _request(
    image: ProviderImage,
    text_prompt: str,
    boxes: list[AnnotationBox] | None = None,
    max_instances: int = 16,
) -> InstancesAnnotationRequest:
    return InstancesAnnotationRequest(
        collection_id=uuid.uuid4(),
        sample_id=image.sample_id,
        text_prompt=text_prompt,
        boxes=boxes,
        max_instances=max_instances,
    )
