"""v1 routes to read tags, to tag and untag samples and to split samples into new tags."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import authorization
from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.api.dependencies.sample_write_check import SampleWriteGuardDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_NO_CONTENT
from lightly_studio.api.routes.api.v1 import collections
from lightly_studio.core.image import add_images
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.errors import NotFoundError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.tag import (
    DirectoryTagsAddRequest,
    TagNamesBatchGetRequest,
    TagNamesBatchGetResponse,
    TagSamplesBody,
    TagSplitRequest,
    TagSplitResponse,
    TagTable,
    TagView,
)
from lightly_studio.resolvers import tag_resolver
from lightly_studio.resolvers.tag_resolver import SplitDefinition

tags_router = APIRouter()


@tags_router.get("/collections/{collection_id}/tags", response_model=TagView)
def v1_read_tag_by_name(session: SessionDep, collection_id: UUID, name: str) -> TagTable:
    """Get a tag of a collection by name."""
    tag = tag_resolver.get_by_name(session=session, tag_name=name, collection_id=collection_id)
    if tag is None:
        raise NotFoundError(f"Tag '{name}' not found.")
    return tag


@tags_router.post("/samples:batchGetTagNames", response_model=TagNamesBatchGetResponse)
def v1_batch_get_tag_names(
    session: SessionDep, request: TagNamesBatchGetRequest
) -> TagNamesBatchGetResponse:
    """Get the sorted tag names of samples. A sample without tags is not in the result."""
    tag_names = tag_resolver.get_names_by_sample_ids(session=session, sample_ids=request.sample_ids)
    return TagNamesBatchGetResponse(tag_names=tag_names)


@tags_router.post(
    "/collections/{collection_id}/tags:add",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.TAG_WRITE))],
)
def v1_add_tag_to_samples(
    session: SessionDep,
    collection_id: UUID,
    body: TagSamplesBody,
    write_guard: SampleWriteGuardDep,
) -> None:
    """Add a tag to samples. Create the tag if it does not exist."""
    collections.get_collection(session=session, collection_id=collection_id)
    write_guard.check_samples(action=Action.TAG_WRITE, sample_ids=body.sample_ids)
    tag = tag_resolver.get_or_create_sample_tag_by_name(
        session=session, collection_id=collection_id, tag_name=body.tag_name
    )
    tag_resolver.add_sample_ids_to_tag_id(
        session=session, tag_id=tag.tag_id, sample_ids=body.sample_ids
    )


@tags_router.post(
    "/collections/{collection_id}/tags:addFromDirectories",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.TAG_WRITE))],
)
def v1_add_directory_tags(
    session: SessionDep,
    collection_id: UUID,
    body: DirectoryTagsAddRequest,
    write_guard: SampleWriteGuardDep,
) -> None:
    """Tag images with the names of the folders between `path` and the image file.

    A negative `tag_depth`, a sample of a different collection, or an image outside of `path`
    gives status 400.
    """
    collections.get_collection(session=session, collection_id=collection_id)
    collections.validate_samples_in_collection(
        session=session, collection_id=collection_id, sample_ids=body.sample_ids
    )
    write_guard.check_samples(action=Action.TAG_WRITE, sample_ids=body.sample_ids)
    add_images.tag_samples_by_directory(
        session=session,
        collection_id=collection_id,
        input_path=body.path,
        sample_ids=body.sample_ids,
        tag_depth=body.tag_depth,
    )


@tags_router.post(
    "/collections/{collection_id}/tags:remove",
    status_code=HTTP_STATUS_NO_CONTENT,
    dependencies=[Depends(authorization.require(action=Action.TAG_WRITE))],
)
def v1_remove_tag_from_samples(
    session: SessionDep,
    collection_id: UUID,
    body: TagSamplesBody,
    write_guard: SampleWriteGuardDep,
) -> None:
    """Remove a tag from samples. A tag that does not exist changes nothing."""
    write_guard.check_samples(action=Action.TAG_WRITE, sample_ids=body.sample_ids)
    tag = tag_resolver.get_by_name(
        session=session, tag_name=body.tag_name, collection_id=collection_id
    )
    if tag is not None:
        tag_resolver.remove_sample_ids_from_tag_id(
            session=session, tag_id=tag.tag_id, sample_ids=body.sample_ids
        )


@tags_router.post(
    "/collections/{collection_id}/tags:split",
    response_model=TagSplitResponse,
    dependencies=[Depends(authorization.require(action=Action.TAG_WRITE))],
)
def v1_split_samples(
    session: SessionDep,
    collection_id: UUID,
    body: TagSplitRequest,
    write_guard: SampleWriteGuardDep,
) -> TagSplitResponse:
    """Assign each sample to exactly one of new tags, in the given relative sizes.

    A collection that is not of images or videos, tag sizes that are not valid, a tag that exists,
    no samples, or a sample of a different collection give status 400.
    """
    collection = collections.get_collection(session=session, collection_id=collection_id)
    if collection.sample_type not in {SampleType.IMAGE, SampleType.VIDEO}:
        raise ValueError("Splitting is only supported for image and video collections.")
    collections.validate_samples_in_collection(
        session=session, collection_id=collection_id, sample_ids=body.sample_ids
    )
    write_guard.check_samples(action=Action.TAG_WRITE, sample_ids=body.sample_ids)
    tag_counts = tag_resolver.split_samples(
        session=session,
        collection_id=collection_id,
        sample_ids=body.sample_ids,
        splits=[
            SplitDefinition(tag_name=name, relative_size=size)
            for name, size in body.tag_sizes.items()
        ],
        seed=body.seed,
    )
    return TagSplitResponse(tag_counts=tag_counts)
