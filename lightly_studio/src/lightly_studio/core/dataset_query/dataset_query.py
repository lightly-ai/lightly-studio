"""Dataset query utilities for filtering, ordering, and slicing samples."""

from __future__ import annotations

import warnings
from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, Generic, Self, cast
from uuid import UUID

import numpy as np
from numpy.typing import NDArray
from typing_extensions import TypeVar  # default= needs Python 3.13.

from lightly_studio.core.dataset_query import annotation_scope_validation, transport_query
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.order_by import OrderByExpression
from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.page_annotations import PageAnnotations
from lightly_studio.core.sample import Sample
from lightly_studio.models.collection import (
    CollectionTable,
    CollectionWithoutChildrenView,
    SampleType,
)
from lightly_studio.models.sample_query import SampleQueryRequest, SampleRecord
from lightly_studio.sampling.sample import SampleIdSnapshot, Sampling
from lightly_studio.services.sample_services.dataset_query_service import SqlSampleQuery
from lightly_studio.transport import active_transport

if TYPE_CHECKING:
    from sqlmodel.sql.expression import SelectOfScalar

_SliceType = slice  # to avoid shadowing built-in slice in type annotations


T = TypeVar("T", default=ImageSample, bound=Sample)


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
        session: object | None = None,
        sample_class: type[T] | None = None,
    ) -> None:
        """Initialize with dataset.

        Args:
            dataset: The dataset to query.
            session: Deprecated, it has no effect. The query gets the samples through the
                active transport.
            sample_class: The class of type `T`.
        """
        if session is not None:
            warnings.warn(
                "The session argument of DatasetQuery is deprecated and has no effect.",
                DeprecationWarning,
                stacklevel=2,
            )
        # TODO(lukas 12/2025): it would be great to assert that sample_class is the same as
        # self.dataset.sample_type.
        self.dataset = dataset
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
    def slice_limit(self) -> int | None:
        """The maximum number of samples of the slice. None means no limit."""
        if self._slice is None or self._slice.stop is None:
            return None
        stop: int = self._slice.stop
        return max(stop - self._offset, 0)

    def build_export_request(self) -> SampleQueryRequest | None:
        """Build the request of an export through the transport.

        None means that the export uses SQL, because the transport cannot send the query.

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
            ValueError: If match() has already been called on this instance, or if an
                annotation field is outside its annotation query.
        """
        if self.match_expression is not None:
            raise ValueError("match() can only be called once per DatasetQuery instance")
        annotation_scope_validation.validate(match_expression=match_expression)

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
        """Deprecated: restrict the results to the samples with IDs in a subquery.

        This method will be removed in a future version.

        Args:
            sample_ids_subquery: A subquery returning the ``sample_id`` values to keep.

        Returns:
            Self for method chaining.

        Raises:
            ValueError: If filter_by_sample_ids() has already been called on this instance.
        """
        warnings.warn(
            "filter_by_sample_ids is deprecated and will be removed in a future version.",
            DeprecationWarning,
            stacklevel=2,
        )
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
        pages: Iterator[Sequence[SampleRecord]]
        if request is None:
            pages = active_transport.get_transport().samples.iter_sql_records(
                collection_id=self.dataset.collection_id,
                sample_type=self.dataset.sample_type,
                query=self._sql_query(),
                include=transport_query.ITER_INCLUDE,
            )
        else:
            pages = transport_query.iter_record_pages(
                collection_id=self.dataset.collection_id, request=request, limit=self.slice_limit
            )
        for records in pages:
            page_annotations = PageAnnotations(sample_ids=[record.sample_id for record in records])
            for record in records:
                yield self._sample_class(record=record, page_annotations=page_annotations)

    def iter_sample_ids(self) -> Iterator[UUID]:
        """Iterate over the IDs of the query results, without the data of the samples."""
        request = self._transport_request()
        if request is None:
            yield from active_transport.get_transport().samples.get_sql_sample_ids(
                collection_id=self.dataset.collection_id,
                sample_type=self.dataset.sample_type,
                query=self._sql_query(),
            )
            return
        pages = transport_query.iter_record_pages(
            collection_id=self.dataset.collection_id,
            request=request.model_copy(update={"include": []}),
            limit=self.slice_limit,
        )
        for records in pages:
            yield from (record.sample_id for record in records)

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
        return transport_query.build_export_request(
            sample_type=self.dataset.sample_type,
            match_expression=self.match_expression,
            order_by=order_by,
            filters_sample_ids=self._sample_ids_subquery is not None,
            offset=self._offset,
        )

    def _build_download_request(self) -> SampleQueryRequest | None:
        """Build the request of an embedding or metadata download. None means SQL.

        Raises:
            UnsupportedQueryError: If the transport is remote and cannot send the query.
        """
        return transport_query.build_download_request(
            sample_type=self.dataset.sample_type,
            match_expression=self.match_expression,
            order_by=self.order_by_expressions or [],
            filters_sample_ids=self._sample_ids_subquery is not None,
            offset=self._offset,
        )

    @property
    def _offset(self) -> int:
        """The number of samples that the slice skips."""
        start: int = 0 if self._slice is None else self._slice.start or 0
        return start

    def _sql_query(self) -> SqlSampleQuery:
        return SqlSampleQuery(
            match_expression=self.match_expression,
            order_by=self.order_by_expressions or [],
            sample_ids=self._sample_ids_subquery,
            offset=self._offset,
            limit=self.slice_limit,
        )

    def to_list(self) -> list[T]:
        """Execute the query and return the results as a list.

        Returns:
            List of Sample objects from the database.
        """
        return list(self)

    def to_embeddings(
        self, embedding_model_name: str | None = None
    ) -> tuple[list[UUID], NDArray[np.float32]]:
        """Get the embeddings of the matching samples as a NumPy array, in the order of the query.

        N is the number of matching samples with an embedding of the model and D is the
        dimension of the model. A sample without an embedding of the model is left out.

        Args:
            embedding_model_name: The name of the embedding model. None uses the default
                embedding model of the dataset.

        Returns:
            The N sample IDs and their embeddings, a float32 array of shape (N, D).

        Raises:
            ValueError: If the dataset has no such embedding model.
            UnsupportedQueryError: In remote mode, for a query with `filter_by_sample_ids`, or with
                a filter or an order that the request cannot express.

        Example:
            ```python
            sample_ids, embeddings = dataset.match(ImageSampleField.width > 100).to_embeddings()
            ```
        """
        return transport_query.get_embeddings(
            query=self,
            request=self._build_download_request(),
            embedding_model_name=embedding_model_name,
        )

    def to_metadata(self) -> dict[UUID, dict[str, Any]]:
        """Get the metadata of the matching samples, in the order of the query.

        A sample without metadata is left out. A value of a complex type, for example
        `GPSCoordinate`, is an object of that type. In remote mode, NaN and infinity come back
        as None.

        Returns:
            The metadata values for each sample ID.

        Raises:
            UnsupportedQueryError: In remote mode, for a query with `filter_by_sample_ids`, or with
                a filter or an order that the request cannot express.

        Example:
            ```python
            import pandas as pd

            metadata = dataset.match(ImageSampleField.width > 100).to_metadata()
            df = pd.DataFrame.from_dict(metadata, orient="index")
            ```
        """
        return transport_query.get_metadata(query=self, request=self._build_download_request())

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
            sample_ids=list(self.iter_sample_ids()),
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
            sample_ids=list(self.iter_sample_ids()),
            tag_sizes=tag_sizes,
            seed=seed,
        )

    def sampling(self) -> Sampling:
        """Sampling interface for this query.

        Mutating the query after calling this method does not affect the returned
        Sampling. With the SQL path, the Sampling takes the matching samples now. With the
        transport, it finds the matching samples when each sampling strategy runs. Only
        image queries use the transport.

        Returns:
            Sampling interface for the samples that match the current query.
        """
        request = self._transport_request()
        if request is not None and self.dataset.sample_type == SampleType.IMAGE:
            return Sampling(
                dataset_id=self.dataset.collection_id, samples=request, limit=self.slice_limit
            )
        snapshot = SampleIdSnapshot(sample_ids=list(self.iter_sample_ids()))
        return Sampling(dataset_id=self.dataset.collection_id, samples=snapshot, limit=None)
