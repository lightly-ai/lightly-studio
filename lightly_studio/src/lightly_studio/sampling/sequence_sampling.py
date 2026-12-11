"""Database-backed video sequence sampling."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from uuid import UUID

import numpy as np
from numpy.typing import NDArray
from sqlmodel import Session

from lightly_studio.models.collection import SampleType
from lightly_studio.resolvers import collection_resolver, tag_resolver, video_frame_resolver
from lightly_studio.sampling import sampling_helpers, sequence_selection
from lightly_studio.sampling.mundig import Mundig
from lightly_studio.sampling.sampling_config import EmbeddingDiversityStrategy, SamplingConfig

logger = logging.getLogger(__name__)


def sampling_via_database_sequences(
    session: Session,
    config: SamplingConfig,
    input_sample_ids: list[UUID],
    preselected_sample_ids: Sequence[UUID],
    existing_tag_id: UUID | None = None,
) -> int:
    """Run mean-proxy sequence sampling on a VIDEO_FRAME collection.

    Args:
        session: Database session used to resolve and store sampling data.
        config: Sampling configuration. ``selected_sequence_length`` must be set.
        input_sample_ids: Candidate frame sample IDs.
        existing_tag_id: Validated result tag ID when extending the preselection.
        preselected_sample_ids: Frame sample IDs that should inform the sampling as
            already selected. They need not be candidates and are included in the
            result tag; they are chunked into sequences of their own that seed the
            selection.

    Returns:
        The number of frame samples in the result tag.
    """
    diversity_strategies = _validate_sequence_sampling(session=session, config=config)
    sequence_length = config.selected_sequence_length
    if sequence_length is None:
        raise RuntimeError("Expected `sequence_length` to be set.")
    preselected_id_set = set(preselected_sample_ids)
    # Candidate and preselected frames are chunked separately.
    preselected_sequences = _load_sequences(
        session=session,
        sample_ids=preselected_sample_ids,
        sequence_length=sequence_length,
        frame_kind="preselected",
    )
    candidate_sequences = _load_sequences(
        session=session,
        sample_ids=[
            sample_id for sample_id in input_sample_ids if sample_id not in preselected_id_set
        ],
        sequence_length=sequence_length,
        frame_kind="candidate",
    )
    # Mundig indices run over both groups, the preselected sequences coming first.
    sequences = preselected_sequences + candidate_sequences
    preselected_indices = list(range(len(preselected_sequences)))
    n_sequences_to_select = min(
        config.n_samples_to_select // sequence_length,
        len(candidate_sequences),
    )
    if n_sequences_to_select == 0:
        logger.warning(
            "No sequences available for sampling. No video has at least "
            f"{sequence_length} candidate frame(s) outside the preselection."
        )
        if preselected_sample_ids:
            tag_resolver.create_result_tag(
                session=session,
                collection_id=config.collection_id,
                tag_name=config.sampling_result_tag_name,
                existing_tag_id=existing_tag_id,
                selected_sample_ids=list(preselected_sample_ids),
            )
        return len(preselected_sample_ids)

    # Flattened in sequence order: `get_embeddings_by_sample_ids` returns embeddings in
    # this same order, which is what lets the reshape below group them positionally.
    frame_sample_ids = [sample_id for sequence in sequences for sample_id in sequence]
    mundig = Mundig()
    for strat in diversity_strategies:
        frame_embeddings = sampling_helpers.get_embeddings_by_sample_ids(
            session=session,
            collection_id=config.collection_id,
            sample_ids=frame_sample_ids,
            embedding_model_name=strat.embedding_model_name,
        )
        if len(frame_embeddings) != len(frame_sample_ids):
            raise ValueError(
                "Expected an embedding for every input sample, got "
                f"{len(frame_embeddings)} embeddings for {len(frame_sample_ids)} samples."
            )
        # Mean-pool each sequence's frame embeddings into a single proxy vector.
        sequence_proxies: NDArray[np.float32] = (
            np.asarray(frame_embeddings, dtype=np.float32)
            .reshape(len(sequences), sequence_length, -1)
            .mean(axis=1)
        )
        mundig.add_diversity(embeddings=sequence_proxies, strength=strat.strength)
    selected_sequence_indices = mundig.run(
        n_samples=len(preselected_indices) + n_sequences_to_select,
        preselected_indices=preselected_indices,
    )
    selected_sample_ids = list(preselected_sample_ids) + [
        sample_id
        for index in selected_sequence_indices[len(preselected_sequences) :]
        for sample_id in sequences[index]
    ]
    tag_resolver.create_result_tag(
        session=session,
        collection_id=config.collection_id,
        tag_name=config.sampling_result_tag_name,
        existing_tag_id=existing_tag_id,
        selected_sample_ids=selected_sample_ids,
    )
    return len(selected_sample_ids)


def _validate_sequence_sampling(
    session: Session,
    config: SamplingConfig,
) -> list[EmbeddingDiversityStrategy]:
    """Check that the config can run as sequence sampling and return its strategies.

    Args:
        session: The database session.
        config: The sampling configuration. ``selected_sequence_length`` must be set.

    Returns:
        The configured diversity strategies.

    Raises:
        ValueError: If the collection is not a VIDEO_FRAME collection, if
            ``n_samples_to_select`` is not a multiple of ``selected_sequence_length``,
            or if any non-diversity strategy is configured.
    """
    sequence_length = config.selected_sequence_length
    if sequence_length is None:
        raise RuntimeError("Expected `sequence_length` to be set.")
    collection_resolver.check_collection_type(
        session=session,
        collection_id=config.collection_id,
        expected_type=SampleType.VIDEO_FRAME,
    )
    if config.n_samples_to_select % sequence_length != 0:
        raise ValueError(
            f"n_samples_to_select ({config.n_samples_to_select}) must be a multiple "
            f"of selected_sequence_length ({sequence_length})."
        )
    diversity_strategies: list[EmbeddingDiversityStrategy] = []
    non_diversity_names: list[str] = []
    for strat in config.strategies:
        if isinstance(strat, EmbeddingDiversityStrategy):
            diversity_strategies.append(strat)
        else:
            non_diversity_names.append(type(strat).__name__)
    if non_diversity_names:
        raise ValueError(
            "selected_sequence_length currently supports only diversity strategies, "
            f"got: {non_diversity_names}."
        )
    return diversity_strategies


def _load_sequences(
    session: Session,
    sample_ids: Sequence[UUID],
    sequence_length: int,
    frame_kind: str,
) -> list[list[UUID]]:
    """Load the given frames and chunk them into complete sequences.

    Args:
        session: The database session.
        sample_ids: Frame sample ids to chunk, without duplicates.
        sequence_length: Number of frames per sequence.
        frame_kind: Names the frames in messages, so that the candidate and the
            preselected chunking stay distinguishable.

    Returns:
        Sequences of frame sample ids, each of length ``sequence_length``.

    Raises:
        ValueError: If a sample id has no video frame metadata.
    """
    if not sample_ids:
        return []
    frames = video_frame_resolver.get_frame_infos_by_ids(session=session, sample_ids=sample_ids)
    if len(frames) != len(sample_ids):
        missing = len(sample_ids) - len(frames)
        raise ValueError(
            f"Sequence sampling requires all {frame_kind} samples to be video frames; "
            f"{missing} sample(s) have no video frame metadata."
        )
    sequences = sequence_selection.create_sequences(frames=frames, sequence_length=sequence_length)
    n_dropped = len(frames) - len(sequences) * sequence_length
    if n_dropped > 0:
        logger.warning(
            f"Dropped {n_dropped} of {len(frames)} {frame_kind} frame(s) that do not fill a "
            f"complete sequence of {sequence_length} frame(s)."
        )
    return sequences
