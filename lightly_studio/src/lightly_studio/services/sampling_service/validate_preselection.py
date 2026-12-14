"""Validation for sampling preselection."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.resolvers import tag_resolver
from lightly_studio.sampling.sampling_via_db import SamplingInputs


def resolve_sampling_inputs(
    session: Session,
    collection_id: UUID,
    preselected_tag_id: UUID | None,
    input_sample_ids: Sequence[UUID],
) -> tuple[str | None, SamplingInputs]:
    """Resolve the retained tag and require its members to match the current filters."""
    if preselected_tag_id is None:
        return None, SamplingInputs(
            input_sample_ids=input_sample_ids, preselected_tag_id=None, preselected_sample_ids=()
        )
    tag = tag_resolver.get_by_id(session=session, tag_id=preselected_tag_id)
    if tag is None or tag.collection_id != collection_id:
        raise ValueError("Invalid preselected sample tag.")
    retained_ids = tag_resolver.get_sample_ids_by_tag_id(session=session, tag_id=preselected_tag_id)
    if not set(retained_ids).issubset(input_sample_ids):
        raise ValueError("All samples in the preselected tag must match the current filters.")
    return tag.name, SamplingInputs(
        input_sample_ids=input_sample_ids,
        preselected_tag_id=preselected_tag_id,
        preselected_sample_ids=retained_ids,
    )


def validate_preselection(
    inputs: SamplingInputs, n_samples_to_select: int, expected_preselected_count: int | None
) -> None:
    """Check that the tag size and number of remaining candidates permit the request."""
    retained_count = len(inputs.preselected_sample_ids)
    if expected_preselected_count is not None and retained_count != expected_preselected_count:
        raise ValueError("The retained selection changed. Refresh its count and try again.")
    n_candidates = len(inputs.input_sample_ids) - retained_count
    if n_candidates >= n_samples_to_select:
        return
    preselection_note = " after excluding preselected samples" if inputs.preselected_tag_id else ""
    raise ValueError(
        f"Cannot select {n_samples_to_select} samples; only {n_candidates} samples are "
        f"available{preselection_note}."
    )
