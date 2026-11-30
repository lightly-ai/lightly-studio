"""Dataset query utilities for filtering, ordering, and slicing samples."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Generic, Self, cast
from uuid import UUID

from sqlalchemy import orm
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar
from typing_extensions import TypeVar  # default= needs Python 3.13.

from lightly_studio.core.dataset_query import transport_query
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.order_by import OrderByExpression, OrderByField
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.sample import Sample
from lightly_studio.database import db_manager
from lightly_studio.models.collection import (
    CollectionTable,
    CollectionWithoutChildrenView,
    SampleType,
)
from lightly_studio.models.group import GroupTable
from lightly_studio.models.image import ImageTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.models.video import VideoFrameTable, VideoTable
from lightly_studio.sampling.sample import SampleIdSnapshot, Sampling
from lightly_studio.transport import active_transport

_SliceType = slice  # to avoid shadowing built-in slice in type annotations


T = TypeVar("T", default=ImageSample, bound=Sample)
Table = TypeVar("Table", default=ImageTable)


class DatasetQuery(Generic[T]):
    """Class for executing a query on a dataset.

    # Filtering, ordering, and slicing samples in a dataset
    Allows filtering, ordering, and slicing of samples in a dataset.
    This class can be accessed via calling `.query()` on a Dataset instance.
    ```python
    dataset : Dataset = ...
    query = dataset.query()
    ```
    The `match()`, `order_by()`, and `slice()` methods can be chained in this order.
    You can also access the methods directly on the Dataset instance:
    ```python
    dataset.match(...) # shorthand for dataset.query().match(...)
    ```

    The object is converted to a SQL query that is lazily evaluated when iterating over
    it or converting it to a list.

    ## match() - Filtering samples
    Filtering is done via the `match()` method.
    ```python
    from lightly_studio.core.dataset_query import ImageSampleField

    query_1 = dataset.query().match(ImageSampleField.width > 100)
    query_2 = dataset.query().match(ImageSampleField.tags.contains('cat'))
    ```
    AND and OR operators are available for combining multiple conditions.
    ```python
    from lightly_studio.core.dataset_query import ImageSampleField, AND, OR

    query = dataset.query().match(
        AND(
            ImageSampleField.height < 200,
            OR(
                ImageSampleField.file_name == 'image.png',
                ImageSampleField.file_name == 'image2.png',
            )
        )
    )
    ```

    ## order_by() - Ordering samples
    The results can be ordered by using `order_by()`. For tie-breaking, multiple fields
    can be provided. The first field has the highest priority. The default is
    ascending order. To order in descending order, use `OrderByField(...).desc()`.
    ```python
    from lightly_studio.core.dataset_query import OrderByField, ImageSampleField
    query = query.order_by(
        OrderByField(ImageSampleField.width),
        OrderByField(ImageSampleField.file_name).desc()
    )
    ```

    ## slice() - Slicing samples
    Slicing can be applied via `slice()` or bracket notation.
    ```python
    query = query.slice(offset=10, limit=20)
    query = query[10:30]  # equivalent to slice(offset=10, limit=20)
    ```

    # Usage of the filtered, ordered and sliced query

    ## Iterating and converting to list
    Finally, the query can be executed by iterating over it or converting to a list.
    ```python
    for sample in query:
        print(sample.file_name)
    samples = query.to_list()
    ```
    The samples returned are instances of the `Sample` class. They are writable, and
    changes to them will be persisted to the database.

    ## Adding tags to matching samples
    The filtered set can also be used to add a tag to all matching samples.
    ```python
    query.add_tag('my_tag')
    ```

    ## Selecting a subset of samples using sampling
    A Sampling interface can be created from the current query. With the SQL path, it
    takes the matching samples at the time of calling sampling(). With the transport, it
    finds the matching samples when each sampling strategy runs.
    ```python
    # Choosing 100 diverse samples from the 'cat' tag.
    # Save them under the tag name "diverse_cats".
    sampling = dataset.query().match(
        ImageSampleField.tags.contains('cat')
    ).sampling()
    sampling.diverse(100, "diverse_cats")
    ```

    ## Exporting the query results
    An export interface can be created from the current query results.
    ```python
    query = dataset.query().match(...)
    export = dataset.export(query)
    export.to_coco_object_detections('/path/to/coco.json')
    ```
    """

    def __init__(
        self,
        dataset: CollectionTable | CollectionWithoutChildrenView,
        session: Session | None = None,
        sample_class: type[T] | None = None,
    ) -> None:
        """Initialize with dataset and database session.

        Args:
            dataset: The dataset to query.
            session: Database session for executing queries. None uses the persistent session
                when a query needs SQL.
            sample_class: The class of type `T`.
        """
        # TODO(lukas 12/2025): it would be great to assert that sample_class is the same as
        # self.dataset.sample_type.
        self.dataset = dataset
        self._session = session
        self.match_expression: MatchExpression | None = None
        self.order_by_expressions: list[OrderByExpression] | None = None
        self._slice: _SliceType | None = None
        self._sample_ids_subquery: SelectOfScalar[UUID] | None = None
        if sample_class is None:
            # TODO(lukas 12/2025): Remove once we introduce ImageDatasetQuery. Right now
            # T=ImageSample is the default, so this is fine.
            self._sample_class = cast(type[T], ImageSample)
        else:
            self._sample_class = sample_class

    @property
    def session(self) -> Session:
        """The database session of the SQL path."""
        return db_manager.persistent_session() if self._session is None else self._session

    @property
    def slice_limit(self) -> int | None:
        """The maximum number of samples of the slice. None means no limit."""
        if self._slice is None or self._slice.stop is None:
            return None
        stop: int = self._slice.stop
        return max(stop - self._offset, 0)

    def build_export_request(self) -> SampleQueryRequest | None:
        """Build the request of an export through the transport.

        None means that the export uses SQL, because the transport cannot send the query or
        cannot use the session of the query.

        Raises:
            UnsupportedQueryError: If the transport is remote and cannot send the query.
        """
        return self._build_request(order_by=self.order_by_expressions or [])

    def build_evaluation_request(self) -> SampleQueryRequest | None:
        """Build the request of an evaluation through the transport. None means SQL.

        The order changes only the samples of a slice, so only the request of a slice has it.

        Raises:
            UnsupportedQueryError: If the transport is remote and cannot send the query.
        """
        order_by = self.order_by_expressions if self._slice is not None else None
        return self._build_request(order_by=order_by or [])

    def match(self, match_expression: MatchExpression) -> Self:
        """Store a field condition for filtering.

        Args:
            match_expression: Defines the filter.

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If match() has already been called on this instance.
        """
        if self.match_expression is not None:
            raise ValueError("match() can only be called once per DatasetQuery instance")

        self.match_expression = match_expression
        return self

    def order_by(self, *order_by: OrderByExpression) -> Self:
        """Store ordering expressions.

        Args:
            order_by: One or more ordering expressions. They are applied in order.
                E.g. first ordering by sample width and then by sample file_name will
                only order the samples with the same sample width by file_name.

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If order_by() has already been called on this instance.
        """
        if self.order_by_expressions:
            raise ValueError("order_by() can only be called once per DatasetQuery instance")

        self.order_by_expressions = list(order_by)
        return self

    def filter_by_sample_ids(self, sample_ids_subquery: SelectOfScalar[UUID]) -> Self:
        """Restrict results to samples whose IDs appear in *sample_ids_subquery*.

        Args:
            sample_ids_subquery: A subquery returning the ``sample_id`` values to keep.

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If filter_by_sample_ids() has already been called on this instance.
        """
        if self._sample_ids_subquery is not None:
            raise ValueError(
                "filter_by_sample_ids() can only be called once per DatasetQuery instance"
            )
        self._sample_ids_subquery = sample_ids_subquery
        return self

    def slice(self, offset: int = 0, limit: int | None = None) -> Self:
        """Apply offset and limit to results.

        Args:
            offset: Number of items to skip from beginning (default: 0).
            limit: Maximum number of items to return (None = no limit).

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If slice() has already been called on this instance.
        """
        if self._slice is not None:
            raise ValueError("slice() can only be called once per DatasetQuery instance")

        # Convert to slice object for internal consistency
        stop = None if limit is None else offset + limit
        self._slice = _SliceType(offset, stop)
        return self

    def __getitem__(self, key: _SliceType) -> Self:
        """Enable bracket notation for slicing.

        Args:
            key: A slice object (e.g., [10:20], [:50], [100:]).

        Returns:
            Self with slice applied.

        Raises:
            TypeError: If key is not a slice object.
            ValueError: If slice contains unsupported features or conflicts with existing slice.
        """
        if not isinstance(key, _SliceType):
            raise TypeError(
                "DatasetQuery only supports slice notation, not integer indexing. "
                "Use execute() to get results as a list for element access."
            )

        # Validate unsupported features
        if key.step is not None:
            raise ValueError("Strides are not supported. Use simple slices like [start:stop].")

        if (key.start is not None and key.start < 0) or (key.stop is not None and key.stop < 0):
            raise ValueError("Negative indices are not supported. Use positive indices only.")

        # Check for conflicts with existing slice
        if self._slice is not None:
            raise ValueError("Cannot use bracket notation after slice() has been called.")

        # Set slice and return self
        self._slice = key
        return self

    def __iter__(self) -> Iterator[T]:
        """Iterate over the query results.

        Returns:
            Iterator of Sample objects from the database.
        """
        request = self._transport_request()
        if request is not None:
            samples = transport_query.iter_samples(
                collection_id=self.dataset.collection_id, request=request, limit=self.slice_limit
            )
            yield from cast(Iterator[T], samples)
            return
        # Reuse the joined base sample so wrapper construction needs no per-sample query.
        if self.dataset.sample_type == SampleType.IMAGE:
            image_query: SelectOfScalar[ImageTable] = (
                select(ImageTable)
                .join(ImageTable.sample)
                .options(orm.contains_eager(ImageTable.sample))
                .where(SampleTable.collection_id == self.dataset.collection_id)
            )
            image_query = self._compose_query(image_query)
            for image_table in self.session.exec(image_query):
                # Calling the constructor of `ImageSample`
                yield self._sample_class(image_table)  # type: ignore[arg-type]
        elif self.dataset.sample_type == SampleType.VIDEO:
            video_query: SelectOfScalar[VideoTable] = (
                select(VideoTable)
                .join(VideoTable.sample)
                .options(orm.contains_eager(VideoTable.sample))
                .where(SampleTable.collection_id == self.dataset.collection_id)
            )
            video_query = self._compose_query(video_query)
            for video_table in self.session.exec(video_query):
                # Calling the constructor of `VideoSample`
                yield self._sample_class(video_table)  # type: ignore[arg-type]
        elif self.dataset.sample_type == SampleType.GROUP:
            group_query: SelectOfScalar[GroupTable] = (
                select(GroupTable)
                .join(GroupTable.sample)
                .options(orm.contains_eager(GroupTable.sample))
                .where(SampleTable.collection_id == self.dataset.collection_id)
            )
            group_query = self._compose_query(group_query)
            for group_table in self.session.exec(group_query):
                # Calling the constructor of `GroupSample`
                yield self._sample_class(group_table)  # type: ignore[arg-type]
        elif self.dataset.sample_type == SampleType.VIDEO_FRAME:
            video_frame_query: SelectOfScalar[VideoFrameTable] = (
                select(VideoFrameTable)
                .join(VideoFrameTable.sample)
                .options(orm.contains_eager(VideoFrameTable.sample))
                .where(SampleTable.collection_id == self.dataset.collection_id)
                # Eager-load the parent video so VideoFrameSample.parent_video does not
                # trigger a query per frame (many-to-one, so no row multiplication).
                .options(orm.joinedload(VideoFrameTable.video))
            )
            video_frame_query = self._compose_query(video_frame_query)
            for video_frame_table in self.session.exec(video_frame_query):
                # Calling the constructor of `VideoFrameSample`
                yield self._sample_class(video_frame_table)  # type: ignore[arg-type]
        else:
            raise NotImplementedError(
                f"Iter is not implemented for sample type {self.dataset.sample_type}"
            )

    def _transport_request(self) -> SampleQueryRequest | None:
        """Get the request for the transport, or None to use SQL."""
        return transport_query.build_request(
            sample_type=self.dataset.sample_type,
            match_expression=self.match_expression,
            order_by=self.order_by_expressions or [],
            filters_sample_ids=self._sample_ids_subquery is not None,
            offset=self._offset,
        )

    def _build_request(self, order_by: Sequence[OrderByExpression]) -> SampleQueryRequest | None:
        # The transport cannot use the session of the query.
        if self._session is not None:
            return None
        return transport_query.build_export_request(
            sample_type=self.dataset.sample_type,
            match_expression=self.match_expression,
            order_by=order_by,
            filters_sample_ids=self._sample_ids_subquery is not None,
            offset=self._offset,
        )

    @property
    def _offset(self) -> int:
        """The number of samples that the slice skips."""
        start: int = 0 if self._slice is None else self._slice.start or 0
        return start

    def _compose_query(self, query: SelectOfScalar[Table]) -> SelectOfScalar[Table]:
        """Applies match expressions, slicing, etc., to the query."""
        # Apply filter if present
        if self.match_expression:
            query = query.where(self.match_expression.get())

        # Apply sample ID subquery filter if present
        if self._sample_ids_subquery is not None:
            query = query.where(col(SampleTable.sample_id).in_(self._sample_ids_subquery))

        # Apply ordering
        order_by_expressions = self.order_by_expressions
        if not order_by_expressions and self.dataset.sample_type == SampleType.IMAGE:
            # TODO(lukas 1/2026): provide default order for other sample types
            order_by_expressions = [OrderByField(ImageSampleField.created_at)]
        if order_by_expressions:
            for order_by in order_by_expressions:
                query = order_by.apply(query)
            # The sample ID breaks ties, as in the transport.
            query = query.order_by(col(SampleTable.sample_id))
        elif self.dataset.sample_type == SampleType.VIDEO_FRAME:
            query = query.join(VideoFrameTable.video).order_by(
                col(VideoTable.file_path_abs),
                col(VideoFrameTable.frame_number),
            )

        # Apply slicing if present
        if self._slice is not None:
            start = self._slice.start or 0
            query = query.offset(start)
            if self._slice.stop is not None:
                limit = max(self._slice.stop - start, 0)
                query = query.limit(limit)
        return query

    def to_list(self) -> list[T]:
        """Execute the query and return the results as a list.

        Returns:
            List of Sample objects from the database.
        """
        return list(self)

    def add_tag(self, tag_name: str) -> None:
        """Add a tag to all samples returned by this query.

        First, creates the tag if it doesn't exist. Then applies the tag to all samples
        that match the current query filters. Samples already having that tag are unchanged,
        as the database prevents duplicates.

        Args:
            tag_name: Name of the tag to add to matching samples.
        """
        active_transport.get_transport().tags.add_to_samples(
            collection_id=self.dataset.collection_id,
            tag_name=tag_name,
            sample_ids=[sample.sample_id for sample in self],
        )

    def split(self, tag_sizes: Mapping[str, int], seed: int | None = None) -> dict[str, int]:
        """Partition the current query result into newly-created sample tags.

        Args:
            tag_sizes: Ordered tag names and their positive relative sizes.
            seed: Optional seed for reproducible assignments.

        Returns:
            The number of samples assigned to each created tag.

        Raises:
            ValueError: If this query is not for images or videos, split definitions
                are invalid, a tag already exists, or the query is empty.
        """
        if self.dataset.sample_type not in {SampleType.IMAGE, SampleType.VIDEO}:
            raise ValueError("Splitting is only supported for image and video datasets.")
        return active_transport.get_transport().tags.split_samples(
            collection_id=self.dataset.collection_id,
            sample_ids=[sample.sample_id for sample in self],
            tag_sizes=tag_sizes,
            seed=seed,
        )

    def sampling(self) -> Sampling:
        """Sampling interface for this query.

        Mutating the query after calling this method does not affect the returned
        Sampling. With the SQL path, the Sampling takes the matching samples now. With the
        transport, it finds the matching samples when each sampling strategy runs.

        Returns:
            Sampling interface for the samples that match the current query.
        """
        request = self._transport_request()
        if request is not None:
            return Sampling(
                dataset_id=self.dataset.collection_id, samples=request, limit=self.slice_limit
            )
        snapshot = SampleIdSnapshot(
            session=self.session, sample_ids=[sample.sample_id for sample in self]
        )
        return Sampling(dataset_id=self.dataset.collection_id, samples=snapshot, limit=None)
