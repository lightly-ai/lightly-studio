"""Previews of all instances that match a text prompt."""

from __future__ import annotations

from lightly_studio.assisted_labeling.provider import (
    AssistedLabelingProvider,
    ProviderImage,
    SegmentationPrompt,
)
from lightly_studio.models.assisted_labeling import (
    InstancesAnnotationRequest,
    InstancesAnnotationResponse,
)
from lightly_studio.services.assisted_labeling_service import (
    convert_prompts,
    run_provider,
    search_area,
    to_annotation_preview,
)

# One mask selects the single-object mode of the provider, which merges all boxes into one object
_MIN_MULTI_INSTANCE_MASKS = 2


def create_instances_preview(
    provider: AssistedLabelingProvider,
    image: ProviderImage,
    request: InstancesAnnotationRequest,
    user_email: str | None,
) -> InstancesAnnotationResponse:
    """Returns the previews of all matching instances sorted by score. Saves nothing.

    The number of instances is limited by `request.max_instances`.

    Args:
        provider: The provider to call.
        image: The image to segment.
        request: The preview request.
        user_email: Email of the user who triggered the call, if known.

    Raises:
        ProviderUnavailableError: If the provider is not configured.
        ProviderError: If the provider fails.
    """
    area = (
        convert_prompts.to_box_prompt(
            box=request.search_area, width=image.width, height=image.height
        )
        if request.search_area is not None
        else None
    )
    search_image = search_area.crop(image=image, area=area) if area else image
    prompt = SegmentationPrompt(
        points=[],
        boxes=convert_prompts.to_box_prompts(
            boxes=request.boxes, width=search_image.width, height=search_image.height
        ),
        text=request.text_prompt,
        max_masks=max(request.max_instances, _MIN_MULTI_INSTANCE_MASKS),
    )
    predictions = run_provider.segment(
        provider=provider,
        image=search_image,
        prompt=prompt,
        operation=run_provider.OPERATION_INSTANCES,
        collection_id=request.collection_id,
        user_email=user_email,
    )
    previews = to_annotation_preview.to_sorted_annotation_previews(
        predictions=(
            search_area.restore(prediction=prediction, area=area, image=image)
            if area is not None
            else prediction
            for prediction in predictions
        ),
        width=image.width,
        height=image.height,
    )
    # `max_masks` can be larger than `max_instances`
    return InstancesAnnotationResponse(predictions=previews[: request.max_instances])
