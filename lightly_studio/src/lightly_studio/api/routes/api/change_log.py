"""API routes for the change log."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path

from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.change_log import ChangeLogEntryView
from lightly_studio.services import change_log_service

change_log_router = APIRouter(tags=["change_log"])


@change_log_router.get("/samples/{sample_id}/change-log")
def get_sample_change_log(
    session: SessionDep,
    sample_id: Annotated[UUID, Path(title="Sample Id", description="The ID of the sample")],
) -> list[ChangeLogEntryView]:
    """Get the change log of a sample, newest first.

    Args:
        session: The database session.
        sample_id: The ID of the sample, for example an image.

    Returns:
        The changes of the annotations and captions of the sample. Consecutive edits of one
        annotation or caption by one person are merged into one entry.
    """
    return change_log_service.get_sample_change_log(session=session, sample_id=sample_id)
