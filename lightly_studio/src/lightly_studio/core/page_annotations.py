"""Load the annotations of a page of samples with one request."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from uuid import UUID

from lightly_studio.models.annotation.annotation_base import AnnotationView
from lightly_studio.transport import active_transport


class PageAnnotations:
    """The annotations of a page of samples, loaded with one request on the first read.

    The samples of one page of a dataset query share this object. Each sample takes its
    annotations once, so the object keeps only the annotations that no sample took yet.
    """

    def __init__(self, sample_ids: Sequence[UUID]) -> None:
        """Initialize PageAnnotations.

        Args:
            sample_ids: The IDs of the samples of the page.
        """
        self._sample_ids = list(sample_ids)
        self._views_by_sample_id: dict[UUID, list[AnnotationView]] | None = None

    def take(self, sample_id: UUID) -> list[AnnotationView]:
        """Remove the annotations of a sample of the page and return them.

        The first call loads the annotations of all samples of the page with one request.
        Call it once for each sample: a second call returns an empty list.
        """
        if self._views_by_sample_id is None:
            self._views_by_sample_id = self._load()
        return self._views_by_sample_id.pop(sample_id, [])

    def _load(self) -> dict[UUID, list[AnnotationView]]:
        views = active_transport.get_transport().annotations.get_by_sample_ids(
            sample_ids=self._sample_ids
        )
        views_by_sample_id: dict[UUID, list[AnnotationView]] = defaultdict(list)
        for view in views:
            views_by_sample_id[view.parent_sample_id].append(view)
        return views_by_sample_id
