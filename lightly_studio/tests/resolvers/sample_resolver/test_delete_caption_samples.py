from __future__ import annotations

from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.caption import CaptionTable
from lightly_studio.models.sample import SampleCreate, SampleTable
from lightly_studio.resolvers import sample_resolver, tag_resolver
from tests.helpers_resolvers import create_caption, create_collection, create_image, create_tag


def test_delete_caption_samples(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    caption = create_caption(
        session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
    )
    caption_collection_id = caption.sample.collection_id
    # A sample without a caption, which `caption_resolver.delete_caption` keeps.
    sample_resolver.create_many(
        session=db_session, samples=[SampleCreate(collection_id=caption_collection_id)]
    )
    tag = create_tag(session=db_session, collection_id=caption_collection_id)
    tag_resolver.add_tag_to_sample(session=db_session, tag_id=tag.tag_id, sample=caption.sample)

    other_collection_id = create_collection(session=db_session).collection_id
    other_image = create_image(session=db_session, collection_id=other_collection_id)
    other_caption = create_caption(
        session=db_session,
        collection_id=other_collection_id,
        parent_sample_id=other_image.sample_id,
    )
    other_tag = create_tag(session=db_session, collection_id=other_caption.sample.collection_id)
    tag_resolver.add_tag_to_sample(
        session=db_session, tag_id=other_tag.tag_id, sample=other_caption.sample
    )

    sample_resolver.delete_caption_samples(session=db_session, collection_id=caption_collection_id)

    assert _sample_ids_in_collection(session=db_session, collection_id=caption_collection_id) == []
    assert tag_resolver.get_tags_by_sample(
        session=db_session, tag_ids=[tag.tag_id, other_tag.tag_id]
    ) == {other_caption.sample_id: {other_tag.tag_id}}
    assert db_session.exec(select(CaptionTable.sample_id)).all() == [other_caption.sample_id]
    # The parent images stay.
    assert _sample_ids_in_collection(session=db_session, collection_id=collection_id) == [
        image.sample_id
    ]


def _sample_ids_in_collection(session: Session, collection_id: UUID) -> list[UUID]:
    return list(
        session.exec(
            select(SampleTable.sample_id).where(col(SampleTable.collection_id) == collection_id)
        ).all()
    )
