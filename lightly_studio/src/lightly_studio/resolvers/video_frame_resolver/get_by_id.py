"""Retrieve the video frame by ID resolver implementation."""

from uuid import UUID

from sqlalchemy.orm.interfaces import LoaderOption
from sqlmodel import Session, select

from lightly_studio.models.video import VideoFrameTable


def get_by_id(
    session: Session, sample_id: UUID, load_option: LoaderOption | None = None
) -> VideoFrameTable | None:
    """Returns the video frame with the sample ID, or None if it does not exist."""
    query = select(VideoFrameTable).where(VideoFrameTable.sample_id == sample_id)
    if load_option is not None:
        query = query.options(load_option)
    return session.exec(query).one_or_none()
