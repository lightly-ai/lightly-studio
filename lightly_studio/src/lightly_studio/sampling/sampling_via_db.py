"""Database sampling functions for the sampling process."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import assert_never
from uuid import UUID, uuid4

import numpy as np
import sqlalchemy
from numpy.typing import NDArray
from sqlmodel import Session, col, select

from lightly_studio.database.db_vector import Embedding
from lightly_studio.models.annotation.annotation_base import (
    CROPPABLE_ANNOTATION_TYPES,
    AnnotationBaseTable,
)
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import (
    annotation_label_resolver,
    annotation_resolver,
    collection_embedding_model_resolver,
    collection_resolver,
    metadata_resolver,
    sample_embedding_resolver,
    tag_resolver,
)
from lightly_studio.sampling import metadata_balancing, sampling_helpers, sequence_sampling
from lightly_studio.sampling.mundig import Mundig
from lightly_studio.sampling.sampling_config import (
    AnnotationClassBalancingStrategy,
    EmbeddingDeduplicationStrategy,
    EmbeddingDiversityStrategy,
    EmbeddingSimilarityStrategy,
    MetadataBalancingStrategy,
    MetadataWeightingStrategy,
    SampleSelectionConfig,
    SamplingConfig,
    Strategy,
    SubpartDiversityStrategy,
)
from lightly_studio.utils import batching

EPSILON = 1e-6

_SAMPLE_EMBEDDING_STRATEGIES = (
    EmbeddingDiversityStrategy,
    EmbeddingDeduplicationStrategy,
    EmbeddingSimilarityStrategy,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SamplingInputs:
    """Candidate IDs and retained tag membership resolved for one sampling operation."""

    input_sample_ids: Sequence[UUID]
    preselected_tag_id: UUID | None
    preselected_sample_ids: Sequence[UUID]


@dataclass(frozen=True)
class SamplingResult:
    """Information about a sampling run in addition to the result tag."""

    n_samples_without_embedding: int
    """Number of candidates left out because they have no embedding of a needed model."""

    n_samples_selected: int
    """Number of samples in the result tag, preselected samples included."""


@dataclass(frozen=True)
class _SamplingContext:
    """Shared inputs used while resolving sampling strategies."""

    collection_id: UUID
    dataset_id: UUID
    input_sample_ids: list[UUID]


def _aggregate_class_distributions(
    input_sample_ids: Sequence[UUID],
    sample_id_to_annotation_label_ids: Mapping[UUID, list[UUID]],
    target_annotation_ids: list[UUID],
) -> NDArray[np.float32]:
    """Aggregates class distributions for a list of samples.

    Args:
        input_sample_ids:
            A list of sample IDs for which to aggregate the class distributions.
        sample_id_to_annotation_label_ids:
            A dictionary mapping sample IDs to a list of their annotation class IDs.
        target_annotation_ids:
            A list of annotation class IDs that are considered for the distribution.
            The order of these IDs determines the order of the columns in the output.

    Returns:
        A numpy array of shape (n_samples, n_labels) where n_samples is the
        number of input samples and n_labels is the number of target annotation
        classes. Each row in the array represents the class distribution for a
        sample, where the values are the counts of each target annotation class.
    """
    n_samples = len(input_sample_ids)
    n_labels = len(target_annotation_ids)

    class_distributions = np.zeros((n_samples, n_labels), dtype=np.float32)
    annotation_id_to_idx = {
        annotation_id: j for j, annotation_id in enumerate(target_annotation_ids)
    }
    for i, sample_id in enumerate(input_sample_ids):
        for annotation_label_id in sample_id_to_annotation_label_ids[sample_id]:
            label_idx = annotation_id_to_idx.get(annotation_label_id)
            if label_idx is not None:
                class_distributions[i, label_idx] += 1

    return class_distributions


def _process_explicit_target_distribution(
    session: Session,
    dataset_id: UUID,
    target_distribution: dict[str, float],
    annotation_label_ids: Sequence[UUID],
) -> tuple[dict[UUID, float], set[UUID], float]:
    """Processes the explicit target distribution.

    Args:
        session: The SQLAlchemy session.
        dataset_id: The dataset ID to look for annotation classes.
        target_distribution:
            A dictionary mapping annotation class names to their target proportions.
        annotation_label_ids:
            A sequence of all annotation class IDs to consider for class balancing.

    Returns:
        Tuple of:
            A dictionary mapping annotation class IDs to their effective target proportions.
            The set of unused annotation class IDs
            The target value remaining to 1.0.

    Raises:
        NotImplementedError: If multiple annotation classes with the same name are found.
        ValueError: If an annotation class name does not exist or if targets sum
            to less than 1.0 and all classes are used.
    """
    label_id_to_target: dict[UUID, float] = {}
    total_targets = 0.0
    for label_name, target in target_distribution.items():
        try:
            annotation_label = annotation_label_resolver.get_by_label_name(
                session=session,
                dataset_id=dataset_id,
                label_name=label_name,
            )
        except sqlalchemy.exc.MultipleResultsFound as e:
            raise NotImplementedError(
                "Multiple annotation classes with the same name not supported yet."
            ) from e
        if annotation_label is None:
            raise ValueError(f"Annotation class with this name does not exist: {label_name}")
        label_id_to_target[annotation_label.annotation_label_id] = target
        total_targets += target

    all_label_ids = set(annotation_label_ids)
    unused_label_ids = all_label_ids - set(label_id_to_target.keys())
    # `total_targets` can be more or less than 1.0. Both can be ignored, sampling will still
    # try correctly to reach the target.
    remaining_ratio = max(1.0 - total_targets, 0.0)
    return label_id_to_target, unused_label_ids, remaining_ratio


def _get_class_balancing_data(  # noqa: C901
    session: Session,
    strat: AnnotationClassBalancingStrategy,
    dataset_id: UUID,
    input_sample_ids: Sequence[UUID],
    annotation_label_ids: Sequence[UUID] | None = None,
) -> tuple[NDArray[np.float32], list[float]]:
    """Helper function to get class balancing data."""
    annotations = _get_annotations_for_class_balancing(
        session=session,
        parent_sample_ids=input_sample_ids,
        annotation_source_id=strat.annotation_source_id,
    )
    if strat.annotation_source_id is not None and not annotations:
        raise ValueError(
            "Annotation source with the given ID does not contain annotations "
            "for the sampled samples."
        )

    if annotation_label_ids is None:
        annotation_label_ids = [annotation.annotation_label_id for annotation in annotations]
    sample_id_to_annotation_label_ids = defaultdict(list)
    for annotation in annotations:
        sample_id_to_annotation_label_ids[annotation.parent_sample_id].append(
            annotation.annotation_label_id
        )

    if strat.target_distribution == "uniform":
        # Keep first-seen order so the distribution columns stay stable and line up with values.
        target_keys = list(dict.fromkeys(annotation_label_ids))
        if not target_keys:
            return np.zeros((len(input_sample_ids), 0), dtype=np.float32), []
        target_values = [1.0 / len(target_keys)] * len(target_keys)
    elif strat.target_distribution == "input":
        # Count the number of times each label appears in the input
        input_label_count = Counter(annotation_label_ids)
        target_keys, target_values = (
            list(input_label_count.keys()),
            list(input_label_count.values()),
        )
    elif isinstance(strat.target_distribution, dict):
        label_id_to_target, unused_label_ids, remaining_ratio = (
            _process_explicit_target_distribution(
                session=session,
                dataset_id=dataset_id,
                target_distribution=strat.target_distribution,
                annotation_label_ids=annotation_label_ids,
            )
        )
        if len(unused_label_ids) >= 1:
            other_uuid = uuid4()
            # Handle the case when not all classes have a target.
            # We replace UUIDs that are present in `unused_label_ids` for `other_uuid` and the
            # target for `other_uuid` is `remaining_ratio`.
            for sample_annotation_label_ids in sample_id_to_annotation_label_ids.values():
                for i, label_id in enumerate(sample_annotation_label_ids):
                    if label_id in unused_label_ids:
                        sample_annotation_label_ids[i] = other_uuid
            label_id_to_target[other_uuid] = remaining_ratio

        target_keys, target_values = (
            list(label_id_to_target.keys()),
            list(label_id_to_target.values()),
        )
    else:
        raise ValueError(f"Unknown distribution type: {type(strat.target_distribution)}")

    class_distributions = _aggregate_class_distributions(
        input_sample_ids=input_sample_ids,
        sample_id_to_annotation_label_ids=sample_id_to_annotation_label_ids,
        target_annotation_ids=target_keys,
    )
    return class_distributions, target_values


def sampling_via_database(
    session: Session,
    config: SamplingConfig,
    input_sample_ids: list[UUID],
    required_embedding_model_names: Sequence[str | None] = (),
    preselected_tag_id: UUID | None = None,
) -> SamplingResult:
    """Run sampling using the provided candidate sample ids.

    First resolves the sampling config to concrete database values.
    Then calls Mundig to run the sampling with pure values.
    Finally creates a tag for the selected set. For regular sampling, the preselected
    samples are included in that set. Passing the preselected tag as
    ``config.sampling_result_tag_name`` grows that tag in place instead, so the selection
    accumulates over repeated runs.

    When ``config.selected_sequence_length`` is set, sampling runs over mean-pooled
    sequence proxies and the tag contains every frame of each selected sequence.
    Otherwise, candidates without an embedding of a model that a strategy uses, or of a
    model in ``required_embedding_model_names``, are left out, and a warning gives
    their count.

    Args:
        session: Database session used to resolve and store sampling data.
        config: Sampling configuration.
        input_sample_ids: Candidate sample IDs.
        preselected_tag_id: Tag ID already validated by the API, when available.
        required_embedding_model_names: Embedding models that the strategies read
            indirectly, for example through precomputed metadata. ``None`` stands for
            the default embedding model of the collection.

    Returns:
        A result with the number of candidates left out for a missing embedding, and the
        number of samples in the result tag.

    Raises:
        ValueError: If the preselected tag does not exist, if its sample IDs are
            not a subset of the input sample IDs, if a preselected sample or every
            input sample lacks an embedding of a needed model, or if the result tag
            name is taken by a tag other than the preselected one.
    """
    tag_id, retained_ids = _get_preselection(
        session=session, config=config, preselected_tag_id=preselected_tag_id
    )
    return sample_and_tag(
        session=session,
        config=config,
        inputs=SamplingInputs(
            input_sample_ids=input_sample_ids,
            preselected_tag_id=tag_id,
            preselected_sample_ids=retained_ids,
        ),
        required_embedding_model_names=required_embedding_model_names,
    )


def sample_and_tag(
    session: Session,
    config: SamplingConfig,
    inputs: SamplingInputs,
    required_embedding_model_names: Sequence[str | None] = (),
) -> SamplingResult:
    """Select and persist samples using the resolved candidate and retained IDs."""
    existing_tag_id = _get_result_tag_id(
        session=session, config=config, preselected_tag_id=inputs.preselected_tag_id
    )

    if config.selected_sequence_length is not None:
        n_samples_selected = sequence_sampling.sampling_via_database_sequences(
            session=session,
            config=config,
            input_sample_ids=inputs.input_sample_ids,
            preselected_sample_ids=inputs.preselected_sample_ids,
            existing_tag_id=existing_tag_id,
        )
        return SamplingResult(n_samples_without_embedding=0, n_samples_selected=n_samples_selected)

    selected_sample_ids, n_samples_without_embedding = select_sample_ids(
        preselected_sample_ids=inputs.preselected_sample_ids,
        session=session,
        config=config,
        input_sample_ids=inputs.input_sample_ids,
        required_embedding_model_names=required_embedding_model_names,
    )
    n_samples_selected = 0
    if selected_sample_ids or existing_tag_id is not None:
        n_samples_selected = tag_resolver.create_result_tag(
            session=session,
            collection_id=config.collection_id,
            tag_name=config.sampling_result_tag_name,
            existing_tag_id=existing_tag_id,
            selected_sample_ids=selected_sample_ids,
        )
    return SamplingResult(
        n_samples_without_embedding=n_samples_without_embedding,
        n_samples_selected=n_samples_selected,
    )


def select_sample_ids(
    session: Session,
    config: SampleSelectionConfig,
    input_sample_ids: Sequence[UUID],
    required_embedding_model_names: Sequence[str | None],
    preselected_sample_ids: Sequence[UUID] | None = None,
) -> tuple[list[UUID], int]:
    """Select samples and return their IDs and the number missing embeddings."""
    if preselected_sample_ids is None:
        _, preselected_sample_ids = _get_preselection(session=session, config=config)

    _check_preselection(
        input_sample_ids=input_sample_ids, preselected_sample_ids=preselected_sample_ids
    )
    embedding_model_names = _get_strategy_embedding_model_names(strategies=config.strategies).union(
        required_embedding_model_names
    )
    input_sample_ids, n_samples_without_embedding = _drop_samples_without_embeddings(
        session=session,
        collection_id=config.collection_id,
        input_sample_ids=input_sample_ids,
        preselected_sample_ids=preselected_sample_ids,
        embedding_model_names=embedding_model_names,
    )
    preselected_indices, n_samples_to_select = _prepare_preselection(
        input_sample_ids=input_sample_ids,
        preselected_sample_ids=preselected_sample_ids,
        n_samples_to_select=config.n_samples_to_select,
    )
    if n_samples_to_select == 0:
        logger.warning("No samples available for sampling.")
        return list(preselected_sample_ids), n_samples_without_embedding

    # Get root dataset id for balancing strategies
    root_collection = collection_resolver.get_root_collection(
        session=session, collection_id=config.collection_id
    )
    dataset_id = root_collection.dataset_id
    context = _SamplingContext(
        collection_id=config.collection_id,
        dataset_id=dataset_id,
        input_sample_ids=input_sample_ids,
    )

    mundig = Mundig()
    for strat in config.strategies:
        _add_strategy_to_mundig(
            session=session,
            context=context,
            strat=strat,
            mundig=mundig,
        )

    selected_indices = mundig.run(
        n_samples=len(preselected_indices) + n_samples_to_select,
        preselected_indices=preselected_indices,
    )
    selected_sample_ids = [input_sample_ids[index] for index in selected_indices]
    return selected_sample_ids, n_samples_without_embedding


def _get_preselection(
    session: Session, config: SampleSelectionConfig, preselected_tag_id: UUID | None = None
) -> tuple[UUID | None, list[UUID]]:
    """Read membership using the validated API tag ID or the SDK tag name."""
    if preselected_tag_id is not None:
        tag = tag_resolver.get_by_id(session=session, tag_id=preselected_tag_id)
        if tag is None or tag.collection_id != config.collection_id:
            raise ValueError("Invalid preselected sample tag.")
    elif config.preselected_tag_name is not None:
        tag = tag_resolver.get_by_name(
            session=session,
            tag_name=config.preselected_tag_name,
            collection_id=config.collection_id,
        )
        if tag is None:
            raise ValueError(f"Preselected tag with name {config.preselected_tag_name} not found.")
    else:
        return None, []
    return tag.tag_id, tag_resolver.get_sample_ids_by_tag_id(session=session, tag_id=tag.tag_id)


def _get_result_tag_id(
    session: Session, config: SamplingConfig, preselected_tag_id: UUID | None
) -> UUID | None:
    """Return the ID of the preselected tag when extending it, or None for a new tag.

    Reusing the preselected tag name is allowed: the run extends the preselection it
    started from. Any other existing tag would silently mix unrelated samples into the
    sampling result.

    Raises:
        ValueError: If the result tag name is taken by another tag.
    """
    existing_tag = tag_resolver.get_by_name(
        session=session,
        tag_name=config.sampling_result_tag_name,
        collection_id=config.collection_id,
    )
    if config.sampling_result_tag_name == config.preselected_tag_name and (
        existing_tag is None or existing_tag.tag_id == preselected_tag_id
    ):
        return preselected_tag_id
    if existing_tag is None:
        return None
    msg = (
        f"Tag with name {config.sampling_result_tag_name} already exists in the "
        f"collection {config.collection_id}. Please use a different tag name."
    )
    raise ValueError(msg)


def _check_preselection(
    input_sample_ids: Sequence[UUID], preselected_sample_ids: Sequence[UUID]
) -> None:
    """Reject preselected sample IDs that repeat or are not in the input.

    Raises:
        ValueError: If the preselected sample IDs are not unique, or not a subset of the
            input sample IDs.
    """
    preselected_set = set(preselected_sample_ids)
    if len(preselected_sample_ids) != len(preselected_set):
        raise ValueError("Preselected sample IDs must be unique.")
    if not preselected_set.issubset(input_sample_ids):
        raise ValueError("Preselected sample IDs must be a subset of input sample IDs.")


def _prepare_preselection(
    input_sample_ids: Sequence[UUID],
    preselected_sample_ids: Sequence[UUID],
    n_samples_to_select: int,
) -> tuple[list[int], int]:
    """Return the preselection indices and the available selection size."""
    sample_id_to_index = {sample_id: index for index, sample_id in enumerate(input_sample_ids)}
    preselected_indices = [sample_id_to_index[sample_id] for sample_id in preselected_sample_ids]
    n_available_samples = len(input_sample_ids) - len(preselected_indices)
    return preselected_indices, min(n_samples_to_select, n_available_samples)


def _drop_samples_without_embeddings(
    session: Session,
    collection_id: UUID,
    input_sample_ids: Sequence[UUID],
    preselected_sample_ids: Sequence[UUID],
    embedding_model_names: Iterable[str | None],
) -> tuple[list[UUID], int]:
    """Leave out the input samples without an embedding of each given model.

    The order of ``input_sample_ids`` is kept, because Mundig indices map back to it.

    Returns:
        The kept sample IDs, and the number of samples left out.

    Raises:
        ValueError: If a preselected sample, or every input sample, lacks an embedding
            of one of these models.
    """
    embedded_sample_ids = sampling_helpers.get_sample_ids_with_embeddings(
        session=session,
        collection_id=collection_id,
        sample_ids=input_sample_ids,
        embedding_model_names=embedding_model_names,
    )
    preselected_without_embedding = set(preselected_sample_ids) - embedded_sample_ids
    if preselected_without_embedding:
        raise ValueError(
            "Preselected samples without an embedding: "
            f"{len(preselected_without_embedding)}. Remove them from the preselected tag."
        )
    kept_sample_ids = [
        sample_id for sample_id in input_sample_ids if sample_id in embedded_sample_ids
    ]
    n_left_out = len(input_sample_ids) - len(kept_sample_ids)
    if n_left_out == 0:
        return kept_sample_ids, n_left_out
    if not kept_sample_ids:
        raise ValueError("No sample has an embedding of every needed model.")
    logger.warning(
        "%d of %d samples have no embedding and were left out of sampling.",
        n_left_out,
        len(input_sample_ids),
    )
    return kept_sample_ids, n_left_out


def _get_strategy_embedding_model_names(strategies: Sequence[Strategy]) -> set[str | None]:
    """Return the embedding model names of the strategies that use sample embeddings."""
    return {
        strat.embedding_model_name
        for strat in strategies
        if isinstance(strat, _SAMPLE_EMBEDDING_STRATEGIES)
    }


def _get_annotations_for_class_balancing(
    session: Session,
    parent_sample_ids: Sequence[UUID],
    annotation_source_id: UUID | None,
) -> list[AnnotationBaseTable]:
    """Resolve annotations that should contribute to class balancing."""
    if annotation_source_id is None:
        return list(
            annotation_resolver.get_all_by_parent_sample_ids(
                session=session,
                parent_sample_ids=parent_sample_ids,
            )
        )

    annotations: list[AnnotationBaseTable] = []
    for batch in batching.batched(items=parent_sample_ids):
        annotations_statement = (
            select(AnnotationBaseTable)
            .join(
                SampleTable,
                col(SampleTable.sample_id) == col(AnnotationBaseTable.sample_id),
            )
            .where(col(AnnotationBaseTable.parent_sample_id).in_(batch))
            .where(col(SampleTable.collection_id) == annotation_source_id)
        )
        annotations.extend(session.exec(annotations_statement).all())
    return annotations


def _fetch_crop_embeddings(
    session: Session,
    collection_to_crop_ids: Mapping[UUID, list[UUID]],
    embedding_model_name: str | None,
) -> dict[UUID, Embedding]:
    """Fetch crop embeddings from every annotation collection and validate dimensions.

    We call ``sample_embedding_resolver`` directly (rather than the
    ``sampling_helpers`` wrapper) so each returned row carries its
    ``sample_id``.  Building the dict from ``row.sample_id`` avoids the
    positional misalignment that ``zip(crop_ids, embeddings)`` would introduce
    when any crop lacks an embedding row (the resolver drops those rows,
    shifting all later embeddings onto the wrong IDs).

    Args:
        session: The database session.
        collection_to_crop_ids: Mapping from annotation collection ID to the
            crop sample IDs that belong to it.
        embedding_model_name: Name of the embedding model to look up in each
            collection.

    Returns:
        A mapping from crop sample ID to its embedding vector.

    Raises:
        ValueError: If embeddings from different collections have different
            dimensionalities.
    """
    crop_id_to_embedding: dict[UUID, Embedding] = {}
    expected_dim: int | None = None
    expected_dim_coll_id: UUID | None = None
    for coll_id, crop_ids in collection_to_crop_ids.items():
        embedding_model_id = collection_embedding_model_resolver.get_model_id_by_name(
            session=session,
            collection_id=coll_id,
            embedding_model_name=embedding_model_name,
        )
        rows = sample_embedding_resolver.get_by_sample_ids(
            session=session,
            sample_ids=crop_ids,
            embedding_model_id=embedding_model_id,
        )
        if rows:
            dim = len(rows[0].embedding)
            if expected_dim is None:
                expected_dim = dim
                expected_dim_coll_id = coll_id
            elif dim != expected_dim:
                raise ValueError(
                    f"Subpart embeddings have inconsistent dimensions across "
                    f"annotation collections: collection {expected_dim_coll_id} "
                    f"has dimension {expected_dim}, but collection {coll_id} has "
                    f"dimension {dim}."
                )
        for row in rows:
            crop_id_to_embedding[row.sample_id] = row.embedding
    return crop_id_to_embedding


def _get_subpart_embeddings(
    session: Session,
    strat: SubpartDiversityStrategy,
    input_sample_ids: Sequence[UUID],
) -> list[list[Embedding]]:
    """Return crop embeddings grouped by parent sample, aligned to ``input_sample_ids``.

    Each position in the returned list corresponds to the same position in
    ``input_sample_ids``.  Samples that have no annotations produce an empty
    inner list and are still eligible for selection.

    Args:
        session: The database session.
        strat: The subpart diversity strategy configuration.
        input_sample_ids: Parent sample IDs for which to retrieve subpart embeddings.

    Returns:
        A list of lists of embeddings, one inner list per input sample.
    """
    if strat.annotation_source_id is not None:
        # Filter crop samples to the specified annotation collection so that only
        # the intended annotation source contributes subpart embeddings.
        annotations = annotation_resolver.get_all_by_parent_sample_ids_and_annotation_collection_id(
            session=session,
            parent_sample_ids=input_sample_ids,
            annotation_collection_id=strat.annotation_source_id,
            annotation_types=CROPPABLE_ANNOTATION_TYPES,
        )
    else:
        annotations = list(
            annotation_resolver.get_all_by_parent_sample_ids(
                session=session,
                parent_sample_ids=input_sample_ids,
                annotation_types=CROPPABLE_ANNOTATION_TYPES,
            )
        )
    if not annotations:
        return [[] for _ in input_sample_ids]

    # Group crop IDs by parent and by collection.
    parent_to_crop_ids: dict[UUID, list[UUID]] = defaultdict(list)
    collection_to_crop_ids: dict[UUID, list[UUID]] = defaultdict(list)
    for annotation in annotations:
        parent_to_crop_ids[annotation.parent_sample_id].append(annotation.sample_id)
        collection_to_crop_ids[annotation.annotation_collection_id].append(annotation.sample_id)

    crop_id_to_embedding = _fetch_crop_embeddings(
        session=session,
        collection_to_crop_ids=collection_to_crop_ids,
        embedding_model_name=strat.embedding_model_name,
    )

    # Build the result aligned to input_sample_ids order. Samples that have
    # no annotations or no embeddings produce an empty inner list.
    result: list[list[Embedding]] = []
    for sample_id in input_sample_ids:
        crop_ids = parent_to_crop_ids.get(sample_id, [])
        result.append(
            [
                crop_id_to_embedding[crop_id]
                for crop_id in crop_ids
                if crop_id in crop_id_to_embedding
            ]
        )
    return result


def _add_strategy_to_mundig(
    session: Session,
    context: _SamplingContext,
    strat: Strategy,
    mundig: Mundig,
) -> None:
    """Resolve one sampling strategy and add it to Mundig."""
    if isinstance(strat, EmbeddingDiversityStrategy):
        mundig.add_diversity(
            embeddings=sampling_helpers.get_embeddings_by_sample_ids(
                session=session,
                collection_id=context.collection_id,
                sample_ids=context.input_sample_ids,
                embedding_model_name=strat.embedding_model_name,
            ),
            strength=strat.strength,
        )
    elif isinstance(strat, EmbeddingDeduplicationStrategy):
        mundig.add_diversity(
            embeddings=sampling_helpers.get_embeddings_by_sample_ids(
                session=session,
                collection_id=context.collection_id,
                sample_ids=context.input_sample_ids,
                embedding_model_name=strat.embedding_model_name,
            ),
            strength=strat.strength,
            stopping_condition_minimum_distance=strat.stopping_condition_minimum_distance,
        )
    elif isinstance(strat, EmbeddingSimilarityStrategy):
        _add_similarity_to_mundig(
            session=session,
            context=context,
            strat=strat,
            mundig=mundig,
        )
    elif isinstance(strat, MetadataWeightingStrategy):
        weights: list[float] = []
        metadata_key = strat.metadata_key
        values_by_sample_id, _ = metadata_resolver.get_metadata_values_for_key(
            session=session,
            collection_id=context.collection_id,
            key=metadata_key,
            sample_ids=context.input_sample_ids,
        )
        for sample_id in context.input_sample_ids:
            weight = values_by_sample_id.get(sample_id)
            if not isinstance(weight, (float, int)):
                raise ValueError(
                    f"Metadata {metadata_key} is not a number, only numbers can be used as weights"
                )
            weights.append(float(weight))
        mundig.add_weighting(
            weights=weights,
            strength=strat.strength,
        )
    elif isinstance(strat, AnnotationClassBalancingStrategy):
        class_distributions, target_values = _get_class_balancing_data(
            session=session,
            strat=strat,
            dataset_id=context.dataset_id,
            input_sample_ids=context.input_sample_ids,
        )
        mundig.add_class_balancing(
            class_distributions=class_distributions,
            target=target_values,
            strength=strat.strength,
        )
    elif isinstance(strat, MetadataBalancingStrategy):
        value_distributions, value_targets = metadata_balancing.get_metadata_balancing_data(
            session=session,
            strat=strat,
            collection_id=context.collection_id,
            input_sample_ids=context.input_sample_ids,
        )
        mundig.add_class_balancing(
            class_distributions=value_distributions,
            target=value_targets,
            strength=strat.strength,
        )
    elif isinstance(strat, SubpartDiversityStrategy):
        subpart_embeddings = _get_subpart_embeddings(
            session=session,
            strat=strat,
            input_sample_ids=context.input_sample_ids,
        )
        mundig.add_subpart_diversity(
            embeddings=subpart_embeddings,
            strength=strat.strength,
        )
    else:
        assert_never(strat)  # pragma: no cover - validation allows only known strategies


def _add_similarity_to_mundig(
    session: Session,
    context: _SamplingContext,
    strat: EmbeddingSimilarityStrategy,
    mundig: Mundig,
) -> None:
    """Resolve the embeddings of a similarity strategy and add it to Mundig."""
    mundig.add_similarity(
        embeddings=sampling_helpers.get_embeddings_by_sample_ids(
            session=session,
            collection_id=context.collection_id,
            sample_ids=context.input_sample_ids,
            embedding_model_name=strat.embedding_model_name,
        ),
        query_embeddings=_get_query_embeddings(
            session=session,
            collection_id=context.collection_id,
            strat=strat,
        ),
        strength=strat.strength,
    )


def _get_query_embeddings(
    session: Session,
    collection_id: UUID,
    strat: EmbeddingSimilarityStrategy,
) -> list[Embedding]:
    """Resolve the embeddings of the query sample tag of a similarity strategy.

    Raises:
        ValueError: If the query tag does not exist or has no embeddings for the model.
    """
    query_tag = tag_resolver.get_by_name(
        session=session,
        tag_name=strat.query_tag_name,
        collection_id=collection_id,
    )
    if query_tag is None:
        raise ValueError(f"Query tag with name {strat.query_tag_name} not found.")
    query_embeddings = sampling_helpers.get_embeddings_by_tag_id(
        session=session,
        collection_id=collection_id,
        tag_id=query_tag.tag_id,
        embedding_model_name=strat.embedding_model_name,
    )
    if not query_embeddings:
        raise ValueError(
            "Query tag "
            f"{strat.query_tag_name} does not have embeddings for embedding model "
            f"{strat.embedding_model_name}."
        )
    return query_embeddings
