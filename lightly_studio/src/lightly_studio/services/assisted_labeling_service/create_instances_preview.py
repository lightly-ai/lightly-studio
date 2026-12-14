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
    to_annotation_preview,
)

# The provider returns its detections up to this cap. More than one mask also keeps the boxes
# as separate examples.
_MAX_MASKS = 128


def create_instances_preview(
    provider: AssistedLabelingProvider,
    image: ProviderImage,
    request: InstancesAnnotationRequest,
    user_email: str | None,
) -> InstancesAnnotationResponse:
    """Returns the previews of all matching instances sorted by score. Saves nothing.

    Args:
        provider: The provider to call.
        image: The image to segment.
        request: The preview request.
        user_email: Email of the user who triggered the call, if known.

    Raises:
        ProviderUnavailableError: If the provider is not configured.
        ProviderError: If the provider fails.
    """
    prompt = SegmentationPrompt(
        points=[],
        boxes=convert_prompts.to_box_prompts(
            boxes=request.boxes, width=image.width, height=image.height
        ),
        text=request.text_prompt,
        max_masks=_MAX_MASKS,
    )
    predictions = run_provider.segment(
        provider=provider,
        image=image,
        prompt=prompt,
        operation=run_provider.OPERATION_INSTANCES,
        collection_id=request.collection_id,
        user_email=user_email,
    )
    previews = to_annotation_preview.to_sorted_annotation_previews(
        predictions=predictions, width=image.width, height=image.height
    )
    return InstancesAnnotationResponse(predictions=previews)
