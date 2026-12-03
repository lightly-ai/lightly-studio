"""Load the snapshots of captions for the change log."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session, col, select

from lightly_studio.models.caption import CaptionTable
from lightly_studio.models.change_log_snapshot import CaptionSnapshot
from lightly_studio.models.sample import SampleTable
from lightly_studio.utils import batching


def load_caption_snapshots(
    session: Session, caption_ids: Sequence[UUID]
) -> dict[UUID, CaptionSnapshot]:
    """Loads the current state of captions from the database.

    The function reads the flushed state, also of rows that are already in the session.

    Args:
        session: Database session.
        caption_ids: IDs of the captions. IDs that do not exist are ignored.

    Returns:
        The snapshot of each caption that exists, by caption ID.
    """
    snapshots: dict[UUID, CaptionSnapshot] = {}
    for batch in batching.batched(items=set(caption_ids)):
        rows = session.exec(
            select(CaptionTable, SampleTable.collection_id)
            .join(SampleTable, col(SampleTable.sample_id) == col(CaptionTable.sample_id))
            .where(col(CaptionTable.sample_id).in_(batch))
            .execution_options(populate_existing=True)
        ).all()
        for caption, collection_id in rows:
            snapshots[caption.sample_id] = CaptionSnapshot.from_table(
                caption=caption, collection_id=collection_id
            )
    return snapshots
