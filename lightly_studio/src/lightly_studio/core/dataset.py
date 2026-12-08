"""LightlyStudio Dataset."""

from __future__ import annotations

import contextlib
import logging
import warnings
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from typing import Any, Generic, Self, TypeVar
from uuid import UUID

import numpy as np
from numpy.typing import ArrayLike
from sqlmodel import Session

from lightly_studio.analytics import tracking
from lightly_studio.core import sample_writes
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.order_by import OrderByExpression
from lightly_studio.core.sample import Sample
from lightly_studio.database import db_manager
from lightly_studio.models.assisted_labeling import DEFAULT_MAX_INSTANCES, DEFAULT_MODEL_THRESHOLD
from lightly_studio.models.auto_label import AutoLabelResult, ModelLabeler, Sam3Labeler
from lightly_studio.models.collection import (
    CollectionCreate,
    CollectionWithoutChildrenView,
    SampleType,
)
from lightly_studio.transport import active_transport

logger = logging.getLogger(__name__)

# Constants
DEFAULT_DATASET_NAME = "default_dataset"

_SliceType = slice  # to avoid shadowing built-in slice in type annotations


T = TypeVar("T", bound=Sample)


class Dataset(Generic[T], ABC):
    """A LightlyStudio Dataset, a generic base for all dataset classes."""

    def __init__(self, collection: CollectionWithoutChildrenView) -> None:
        """Initialize a LightlyStudio Dataset."""
        self._inner = collection

    @property
    def session(self) -> Session:
        """Deprecated: the database session of the Python API. Not supported in remote mode."""
        warnings.warn(
            "dataset.session is deprecated and will be removed in a future version. "
            "Use the methods of the dataset, for example `dataset.query()`.",
            DeprecationWarning,
            stacklevel=2,
        )
        return db_manager.persistent_session()

    @staticmethod
    @abstractmethod
    def sample_type() -> SampleType:
        """Returns the sample type."""

    @staticmethod
    @abstractmethod
    def sample_class() -> type[T]:
        """Returns the sample class type."""

    def __iter__(self) -> Iterator[T]:
        """Iterate over samples in the dataset."""
        return self.query().__iter__()

    def get_sample(self, sample_id: UUID) -> T:
        """Get a single sample from the dataset by its ID.

        Args:
            sample_id: The UUID of the sample to retrieve.

        Returns:
            A single sample object.

        Raises:
            IndexError: If no sample is found with the given sample_id.
        """
        records = active_transport.get_transport().samples.get_records(
            sample_type=self.sample_type(), sample_ids=[sample_id], include=[]
        )
        if not records:
            raise IndexError(f"No sample found for sample_id: {sample_id}")
        return self.sample_class()(record=records[0])

    @property
    def collection_id(self) -> UUID:
        """Get the collection ID."""
        return self._inner.collection_id

    @property
    def dataset_id(self) -> UUID:
        """Get the dataset ID."""
        return self._inner.dataset_id

    @property
    def name(self) -> str:
        """Get the dataset name."""
        return self._inner.name

    def query(self) -> DatasetQuery[T]:
        """Create a DatasetQuery for this dataset.

        Returns:
            A DatasetQuery instance for querying samples in this dataset.
        """
        return DatasetQuery(dataset=self._inner, sample_class=self.sample_class())

    def match(self, match_expression: MatchExpression) -> DatasetQuery[T]:
        """Create a query on the dataset and store a field condition for filtering.

        Args:
            match_expression: Defines the filter.

        Returns:
            DatasetQuery for method chaining.
        """
        return self.query().match(match_expression)

    def order_by(self, *order_by: OrderByExpression) -> DatasetQuery[T]:
        """Create a query on the dataset and store ordering expressions.

        Args:
            order_by: One or more ordering expressions. They are applied in order.
                E.g. first ordering by sample width and then by sample file_name will
                only order the samples with the same sample width by file_name.

        Returns:
            DatasetQuery for method chaining.
        """
        return self.query().order_by(*order_by)

    def slice(self, offset: int = 0, limit: int | None = None) -> DatasetQuery[T]:
        """Create a query on the dataset and apply offset and limit to results.

        Args:
            offset: Number of items to skip from beginning (default: 0).
            limit: Maximum number of items to return (None = no limit).

        Returns:
            DatasetQuery for method chaining.
        """
        return self.query().slice(offset, limit)

    def __getitem__(self, key: _SliceType) -> DatasetQuery[T]:
        """Create a query on the dataset and enable bracket notation for slicing.

        Args:
            key: A slice object (e.g., [10:20], [:50], [100:]).

        Returns:
            DatasetQuery with slice applied.

        Raises:
            TypeError: If key is not a slice object.
            ValueError: If slice contains unsupported features or conflicts with existing slice.
        """
        return self.query()[key]

    def compute_typicality_metadata(
        self,
        embedding_model_name: str | None = None,
        metadata_name: str = "typicality",
    ) -> None:
        """Computes typicality from embeddings, for K nearest neighbors.

        Args:
            embedding_model_name:
                The name of the embedding model to use. If not given, the default
                embedding model is used.
            metadata_name:
                The name of the metadata to store the typicality values in. If not give, the default
                name "typicality" is used.
        """
        active_transport.get_transport().compute.compute_typicality(
            collection_id=self.collection_id,
            embedding_model_name=embedding_model_name,
            metadata_name=metadata_name,
        )

    def compute_similarity_metadata(
        self,
        query_tag_name: str,
        embedding_model_name: str | None = None,
        metadata_name: str | None = None,
    ) -> str:
        """Computes similarity with respect to a query tag.

        Args:
            query_tag_name:
                The name of the tag to use for the query.
            embedding_model_name:
                The name of the embedding model to use. If not given, the default
                embedding model is used.
            metadata_name:
                The name of the metadata to store the similarity values in.
                If not given, a name is generated automatically.

        Returns:
            The name of the metadata storing the similarity values.
        """
        return active_transport.get_transport().compute.compute_similarity(
            collection_id=self.collection_id,
            query_tag_name=query_tag_name,
            embedding_model_name=embedding_model_name,
            metadata_name=metadata_name,
        )

    def update_metadata(
        self,
        sample_metadata: list[tuple[UUID, Mapping[str, Any]]],
    ) -> None:
        """Bulk update metadata for multiple samples in the dataset.

        If a sample does not have metadata, a new metadata row is created. If a sample already has
        metadata, the new key-value pairs are merged with the existing metadata.

        Note: we do not check for performance reasons if the sample IDs actually belong to this
        dataset.

        Args:
            sample_metadata: List of `(sample ID, metadata_map)` tuples, where
                `metadata_map` is a mapping from string to any type, for example
                `{"weather": "cloudy", "temperature": 25}`.

        Example:
            ```python
            dataset.update_metadata([
                (UUID("..."), {"weather": "sunny"}),
                (UUID("..."), {"weather": "cloudy", "temperature": 25}),
            ])
            ```
        """
        active_transport.get_transport().metadata.update(sample_metadata=sample_metadata)

    def add_embeddings(
        self,
        sample_ids: Sequence[UUID],
        embeddings: ArrayLike,
        embedding_model_name: str,
    ) -> None:
        """Add embeddings that you computed, for example with your own embedding model.

        Use the embeddings in sampling and similarity with `embedding_model_name`, for example
        `dataset.compute_typicality_metadata(embedding_model_name="my_model")`. The default
        embedding model of the dataset does not change. A sample that already has an embedding
        of the embedding model keeps it, and a warning gives the number of these samples. A
        remote server gets the embeddings in parts. If a part fails, the parts before it stay
        stored. A retry with the same arguments is safe, because those samples keep their
        embeddings.

        N is the number of samples and D is the dimension of the embeddings.

        Args:
            sample_ids: The N samples of the dataset, one for each row of `embeddings`.
            embeddings: The embeddings of shape (N, D) as an array-like, for example a NumPy
                array, a detached CPU tensor or a list of lists.
            embedding_model_name: The name of the embedding model. If the dataset has no
                embedding model with this name, it is created with the dimension of
                `embeddings`. It must not be the name of an embedding model that an embedder
                computes, for example a built-in model.

        Raises:
            ValueError: If `embeddings` is not a 2-D array of finite numbers with one row for
                each sample, a row is a zero vector, a sample ID is not unique, a sample is not
                in the dataset, an embedder computes the embedding model, or the embedding
                model has a different dimension.

        Example:
            ```python
            samples = list(dataset)
            embeddings = np.array([my_model.embed(sample.file_path_abs) for sample in samples])
            dataset.add_embeddings(
                sample_ids=[sample.sample_id for sample in samples],
                embeddings=embeddings,
                embedding_model_name="my_model",
            )
            dataset.compute_typicality_metadata(embedding_model_name="my_model")
            ```
        """
        active_transport.get_transport().embeddings.add(
            collection_id=self.collection_id,
            embedding_model_name=embedding_model_name,
            sample_ids=sample_ids,
            embeddings=np.asarray(embeddings),
        )
        tracking.track(
            event=tracking.EMBEDDINGS_ADDED,
            properties={
                "source": "sdk",
                "sample_count": len(sample_ids),
                "remote": active_transport.is_remote(),
            },
        )

    def auto_label(  # noqa: PLR0913
        self,
        model_id: str,
        annotation_source: str | None = None,
        threshold: float = DEFAULT_MODEL_THRESHOLD,
        class_names: Sequence[str] | None = None,
        sample_ids: Sequence[UUID] | None = None,
        relabel: bool = False,
    ) -> AutoLabelResult:
        """Label the images or video frames with a labeling model and save the annotations.

        Register the model first with `ls.register_labeling_model` or
        `ls.register_remote_labeling_model`. The model gets the images in batches through
        `LabelingModel.predict_batch`. If the annotation source exists, the samples that it
        already covers are skipped, so a second call continues a stopped run. Set `relabel` to
        label them again.

        Args:
            model_id: The ID of the labeling model.
            annotation_source: The annotation source of the new annotations. None uses
                `model_id`.
            threshold: Minimum confidence score of an annotation, from 0 to 1.
            class_names: The annotation classes to keep. None keeps all classes.
            sample_ids: The samples to label. None labels all samples of the dataset.
            relabel: True labels the covered samples again and replaces their annotations in
                the annotation source.

        Returns:
            The number of labeled, failed and skipped samples and of new annotations.

        Example:
            ```python
            ls.register_labeling_model(model=MyDetector())
            dataset.auto_label(model_id="my-detector", threshold=0.4)
            ```
        """
        labeler = ModelLabeler(
            model_id=model_id,
            threshold=threshold,
            class_names=None if class_names is None else list(class_names),
        )
        return active_transport.get_transport().compute.auto_label(
            collection_id=self.collection_id,
            labeler=labeler,
            annotation_source=annotation_source or model_id,
            sample_ids=sample_ids,
            relabel=relabel,
        )

    def auto_label_with_sam3(  # noqa: PLR0913
        self,
        prompts: Sequence[str],
        annotation_source: str = "sam3",
        threshold: float = DEFAULT_MODEL_THRESHOLD,
        max_instances: int = DEFAULT_MAX_INSTANCES,
        boxes_only: bool = False,
        sample_ids: Sequence[UUID] | None = None,
        relabel: bool = False,
    ) -> AutoLabelResult:
        """Label the images or video frames with SAM3 text prompts and save the annotations.

        SAM3 finds all instances of each prompt. The prompt is the annotation class of its
        annotations. If the annotation source exists, the samples that it already covers are
        skipped. Set `relabel` to label them again, for example with other prompts.

        Args:
            prompts: The text prompts, for example `["car", "person"]`.
            annotation_source: The annotation source of the new annotations.
            threshold: Minimum confidence score of an annotation, from 0 to 1.
            max_instances: Maximum number of annotations for each prompt and sample.
            boxes_only: True saves bounding boxes, False saves segmentation masks.
            sample_ids: The samples to label. None labels all samples of the dataset.
            relabel: True labels the covered samples again and replaces their annotations in
                the annotation source.

        Returns:
            The number of labeled, failed and skipped samples and of new annotations.
        """
        labeler = Sam3Labeler(
            prompts=list(prompts),
            threshold=threshold,
            max_instances=max_instances,
            boxes_only=boxes_only,
        )
        return active_transport.get_transport().compute.auto_label(
            collection_id=self.collection_id,
            labeler=labeler,
            annotation_source=annotation_source,
            sample_ids=sample_ids,
            relabel=relabel,
        )

    @contextlib.contextmanager
    def batch(self) -> Iterator[None]:
        """Collect the sample writes in a `with` block and send them as bulk calls at the end.

        Use it to change many samples with few requests:
        ```python
        with dataset.batch():
            for sample in dataset:
                sample.add_tag("reviewed")
                sample.metadata["score"] = 0.5
        ```

        The block collects the writes of tags, metadata, captions, annotations and fields, for
        example `sample.width = 640`, of all samples. If an exception leaves the outermost
        block, the collected writes are not sent, but the samples can still show them. A nested
        block joins the outer block. Reads in the block can return the data from before the
        block. Other writes, for example `dataset.update_metadata` or `annotation.x = 10`, are
        sent at once, before the collected writes. The bulk calls are not atomic: if one call
        fails, the calls before it stay stored.
        """
        sample_writes.reset_single_write_count()
        with sample_writes.batch(transport=active_transport.get_transport()):
            yield


class BaseSampleDataset(Dataset[T], ABC):
    """A Dataset extension that provides load or create functionality."""

    @classmethod
    def create(cls, name: str | None = None) -> Self:
        """Create a new dataset.

        Args:
            name: The name of the dataset. If None, a default name is used.
        """
        if name is None:
            name = DEFAULT_DATASET_NAME

        collection = active_transport.get_transport().collections.create(
            collection=CollectionCreate(name=name, sample_type=cls.sample_type()),
        )
        return cls(collection=collection)

    @classmethod
    def load(cls, name: str | None = None) -> Self:
        """Load an existing dataset."""
        collection = load_root_collection(name=name, sample_type=cls.sample_type())
        if collection is None:
            raise ValueError(f"Dataset with name '{name}' not found.")
        return cls(collection=collection)

    @classmethod
    def load_or_create(cls, name: str | None = None) -> Self:
        """Create a new image dataset or load an existing one.

        Args:
            name: The name of the dataset. If None, a default name is used.
        """
        collection = load_root_collection(name=name, sample_type=cls.sample_type())
        if collection is None:
            return cls.create(name=name)
        return cls(collection=collection)


def load_root_collection(
    sample_type: SampleType, name: str | None = None
) -> CollectionWithoutChildrenView | None:
    """Load an existing root collection.

    Args:
        name: The name of the collection. If None, a default name is used.
        sample_type: The type of samples in the dataset. Defaults to SampleType.IMAGE.

    Return:
        A collection if it exists, or None if it doesn't.
    """
    if name is None:
        name = DEFAULT_DATASET_NAME

    collection = active_transport.get_transport().collections.get_by_name(
        name=name, parent_collection_id=None
    )
    if collection is None:
        return None
    if collection.sample_type != sample_type:
        raise ValueError(
            f"Dataset with name '{name}' already exists with sample type "
            f"'{collection.sample_type.value}', but '{sample_type.value}' was requested."
        )
    return collection
