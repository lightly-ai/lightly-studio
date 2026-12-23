"""The check of the samples that a request writes to, and its default.

A deployment replaces `get_sample_write_check` to limit the samples that a user may write to.
The routes that write annotations, captions or the tags of samples call `SampleWriteGuardDep`
before they write. The sampling routes also write tags.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from lightly_studio.api.dependencies.authorization import Action, ActionBase
from lightly_studio.database import db_array
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import annotation_resolver, caption_resolver, object_track_resolver


class SampleWriteCheck(Protocol):
    """Decides which samples the user of the request may write to."""

    def check(self, session: Session, action: ActionBase, sample_ids: Collection[UUID]) -> None:
        """Raise `ForbiddenError` if the user may not do `action` on each of the samples.

        `sample_ids` is not empty and has no duplicates. For annotations and captions it has the
        parent samples. A tag or a caption can also be on an annotation, so a sample ID can be
        the ID of an annotation. An ID that does not exist can also be in it. The routes call
        this method before they write.

        Decide for a sequence as a whole. A write to an object track can also change other groups
        of the same sequence, and the call then has only the sequence or the changed group.
        """


def get_sample_write_check() -> SampleWriteCheck | None:
    """Return None: the user may write to every sample."""
    return None


class SampleWriteGuard:
    """Calls the sample write check of the deployment with the samples of a write.

    Reads nothing from the database if the deployment has no check.
    """

    def __init__(
        self,
        session: SessionDep,
        write_check: Annotated[SampleWriteCheck | None, Depends(get_sample_write_check)],
    ) -> None:
        """Take the session and the check of the request."""
        self._session = session
        self._write_check = write_check

    @property
    def has_check(self) -> bool:
        """If the deployment limits the samples that the user may write to."""
        return self._write_check is not None

    def check_samples(self, action: Action, sample_ids: Collection[UUID]) -> None:
        """Check a write to `sample_ids`."""
        if self._write_check is not None and sample_ids:
            self._write_check.check(
                session=self._session, action=action, sample_ids=set(sample_ids)
            )

    def check_query(
        self, action: Action, sample_ids_query: SelectOfScalar[UUID]
    ) -> SelectOfScalar[UUID]:
        """Check a write to the samples that the query returns.

        Returns the query that the write must use. It matches only the checked samples, but
        `sample_ids_query` can match other samples when it runs again.
        """
        if self._write_check is None:
            return sample_ids_query
        sample_ids = self._session.exec(sample_ids_query).all()
        self.check_samples(action=action, sample_ids=sample_ids)
        return select(SampleTable.sample_id).where(
            db_array.in_array(column=col(SampleTable.sample_id), values=sample_ids)
        )

    def check_annotations(self, annotation_ids: Collection[UUID]) -> None:
        """Check a write to annotations. IDs that do not exist are ignored."""
        if self._write_check is not None:
            self.check_samples(
                action=Action.ANNOTATION_WRITE,
                sample_ids=annotation_resolver.get_parent_sample_ids(
                    session=self._session, annotation_ids=annotation_ids
                ),
            )

    def check_annotations_with_object_tracks(
        self,
        annotation_ids: Collection[UUID],
        object_track_ids: Collection[UUID] = (),
        single_annotation_ids: Collection[UUID] = (),
    ) -> None:
        """Check a write that also changes the other annotations of the object tracks.

        These are the tracks of `annotation_ids` and `object_track_ids`. The write changes
        `single_annotation_ids` without the other annotations of their tracks.
        """
        if self._write_check is not None:
            self.check_samples(
                action=Action.ANNOTATION_WRITE,
                sample_ids=annotation_resolver.get_parent_sample_ids_with_object_tracks(
                    session=self._session, annotation_ids=annotation_ids
                )
                | annotation_resolver.get_parent_sample_ids_by_object_track_ids(
                    session=self._session, object_track_ids=object_track_ids
                )
                | annotation_resolver.get_parent_sample_ids(
                    session=self._session, annotation_ids=single_annotation_ids
                ),
            )

    def check_object_track_tree(self, object_track_id: UUID) -> None:
        """Check a write to the annotations of an object track and of its descendants."""
        if self._write_check is not None:
            self.check_annotations_with_object_tracks(
                annotation_ids=[],
                object_track_ids={object_track_id}
                | object_track_resolver.get_descendant_ids(
                    session=self._session, object_track_id=object_track_id
                ),
            )

    def check_captions(self, caption_ids: Collection[UUID]) -> None:
        """Check a write to captions. IDs that do not exist are ignored."""
        if self._write_check is not None:
            captions = caption_resolver.get_by_ids(
                session=self._session, sample_ids=list(caption_ids)
            )
            self.check_samples(
                action=Action.CAPTION_WRITE,
                sample_ids=[caption.parent_sample_id for caption in captions],
            )


SampleWriteGuardDep = Annotated[SampleWriteGuard, Depends()]
