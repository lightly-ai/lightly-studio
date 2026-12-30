"""Add the effective attribute values to annotation views."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence, Set
from typing import NamedTuple
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationView
from lightly_studio.models.attribute import (
    AttributeOptionView,
    AttributeValueSource,
    AttributeValueView,
    AttributeView,
    AttributeWithOptions,
)
from lightly_studio.resolvers import (
    attribute_resolver,
    attribute_value_resolver,
    collection_resolver,
)


class _EffectiveValue(NamedTuple):
    """The effective value of an attribute on an annotation."""

    attribute_option_id: UUID
    source: AttributeValueSource


def add_values_to_views(
    session: Session, annotations: Sequence[AnnotationView]
) -> list[AnnotationView]:
    """Get copies of annotation views with the effective attribute values of the annotations.

    The effective value is the value that is stored on the annotation. Else it is the nearest
    earlier value on the same object track, in the same video or sequence.

    Args:
        session: The database session.
        annotations: The annotation views. They can be in different datasets.

    Returns:
        The views in the same order. `attribute_values` has one entry for each attribute with
        a value, in the order of the creation of the attributes.
    """
    if not annotations:
        return []
    attributes = _get_attributes(
        session=session,
        collection_ids={annotation.annotation_collection_id for annotation in annotations},
    )
    values_by_annotation_id = (
        _get_effective_values(
            session=session,
            annotation_ids=[annotation.sample_id for annotation in annotations],
            tracked_annotation_ids=[
                annotation.sample_id
                for annotation in annotations
                if annotation.object_track_id is not None
            ],
        )
        if attributes
        else {}
    )
    options_by_id = {
        option.attribute_option_id: option
        for attribute in attributes
        for option in attribute.options
    }
    return [
        annotation.model_copy(
            update={
                "attribute_values": _build_value_views(
                    values_by_attribute_id=values_by_annotation_id.get(annotation.sample_id, {}),
                    attributes=attributes,
                    options_by_id=options_by_id,
                )
            }
        )
        for annotation in annotations
    ]


def _get_attributes(session: Session, collection_ids: Set[UUID]) -> list[AttributeWithOptions]:
    """Get the attributes of the datasets of the collections.

    The attributes of one dataset are in the order of their creation.
    """
    dataset_ids = collection_resolver.get_dataset_ids_by_ids(
        session=session, collection_ids=collection_ids
    )
    return [
        attribute
        for dataset_id in dataset_ids
        for attribute in attribute_resolver.get_all_by_dataset_id(
            session=session, dataset_id=dataset_id
        )
    ]


def _get_effective_values(
    session: Session, annotation_ids: Sequence[UUID], tracked_annotation_ids: Sequence[UUID]
) -> dict[UUID, dict[UUID, _EffectiveValue]]:
    """Get the effective values by annotation ID and attribute ID.

    Only the annotations in `tracked_annotation_ids` can inherit a value.
    """
    inherited_values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=session, annotation_ids=tracked_annotation_ids
    )
    own_values = attribute_value_resolver.get_by_sample_ids(
        session=session, sample_ids=annotation_ids
    )
    values: defaultdict[UUID, dict[UUID, _EffectiveValue]] = defaultdict(dict)
    for inherited_value in inherited_values:
        values[inherited_value.annotation_id][inherited_value.attribute_id] = _EffectiveValue(
            attribute_option_id=inherited_value.attribute_option_id,
            source=AttributeValueSource.INHERITED,
        )
    # An own value replaces the inherited value.
    for own_value in own_values:
        values[own_value.sample_id][own_value.attribute_id] = _EffectiveValue(
            attribute_option_id=own_value.attribute_option_id,
            source=AttributeValueSource.SET,
        )
    return values


def _build_value_views(
    values_by_attribute_id: Mapping[UUID, _EffectiveValue],
    attributes: Sequence[AttributeWithOptions],
    options_by_id: Mapping[UUID, AttributeOptionView],
) -> list[AttributeValueView]:
    """Build the views of the values, in the order of the attributes."""
    return [
        AttributeValueView(
            attribute=AttributeView(attribute_id=attribute.attribute_id, name=attribute.name),
            option=options_by_id[value.attribute_option_id],
            source=value.source,
        )
        for attribute in attributes
        if (value := values_by_attribute_id.get(attribute.attribute_id)) is not None
    ]
