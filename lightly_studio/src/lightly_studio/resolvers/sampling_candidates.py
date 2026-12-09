"""Resolve the sample IDs eligible for sampling in a collection."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel
from sqlmodel import Session
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.errors import SamplingFilterError
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import (
    collection_embedding_model_resolver,
    grid_filter_sample_ids,
    similarity_utils,
)
from lightly_studio.resolvers.grid_filter import SamplingFilter
from lightly_studio.resolvers.image_filter import ImageFilter
from lightly_studio.resolvers.mcap_group_sequence_resolver.mcap_sequence_filter import (
    McapSequenceFilter,
)
from lightly_studio.resolvers.video_resolver.video_filter import VideoFilter


class SamplingScope(BaseModel):
    """Grid filters and text search that determine the sampling candidates."""

    similarity_search: bool = False
    filter: SamplingFilter | None = None


def get_sample_ids(
    session: Session, collection: CollectionTable, scope: SamplingScope
) -> list[UUID]:
    """Return all sample IDs that match the sampling scope."""
    query = build_query(session=session, collection=collection, scope=scope)
    return list(session.exec(query).all())


def build_query(
    session: Session, collection: CollectionTable, scope: SamplingScope
) -> SelectOfScalar[UUID]:
    """Build the candidate query shared by sampling and preselection counts."""
    filter_types: dict[SampleType, type[SamplingFilter]] = {
        SampleType.IMAGE: ImageFilter,
        SampleType.VIDEO: VideoFilter,
        SampleType.SEQUENCE: McapSequenceFilter,
    }
    filter_type = filter_types.get(collection.sample_type)
    if filter_type is None:
        raise SamplingFilterError(
            "Sampling is only supported for image, video and sequence collections."
        )
    if scope.filter is not None and not isinstance(scope.filter, filter_type):
        raise SamplingFilterError(
            f"Invalid filter type for {collection.sample_type.value} collection."
        )
    query = grid_filter_sample_ids.build_sample_ids_query(
        session=session,
        collection_id=collection.collection_id,
        grid_filter=scope.filter or filter_type(),
    )
    if not scope.similarity_search:
        return query
    model_id = collection_embedding_model_resolver.get_default_by_collection_id(
        session=session, collection_id=collection.collection_id
    )
    return similarity_utils.apply_similarity_join(
        query=query, sample_id_column=SampleTable.sample_id, embedding_model_id=model_id
    )
