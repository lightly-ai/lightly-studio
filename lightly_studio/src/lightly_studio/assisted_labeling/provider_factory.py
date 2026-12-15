"""Choice of the SAM 3 provider for assisted labeling."""

from __future__ import annotations

from lightly_studio.assisted_labeling import fal_sam3_provider, triton_sam3_provider
from lightly_studio.assisted_labeling.provider import AssistedLabelingProvider


def get_provider() -> AssistedLabelingProvider:
    """Returns the Triton provider if its server URL is set, else the fal.ai provider."""
    if triton_sam3_provider.is_configured():
        return triton_sam3_provider.get_provider()
    return fal_sam3_provider.get_provider()
