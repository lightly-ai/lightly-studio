"""Preview a sampling result in the request transaction."""

from collections.abc import Sequence
from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.collection import CollectionTable
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.sampling_config import SampleSelectionConfig
from lightly_studio.services import sampling_metadata


def preview_sampling(
    session: Session,
    collection: CollectionTable,
    config: SampleSelectionConfig,
    input_sample_ids: Sequence[UUID],
    computations: list[sampling_metadata.MetadataComputation],
) -> list[UUID]:
    """Return selected IDs and roll back the dedicated request session."""
    # Metadata resolvers may commit. Keep their writes inside the outer transaction.
    try:
        with Session(
            bind=session.connection(), join_transaction_mode="rollback_only"
        ) as preview_session:
            sampling_metadata.compute_metadata(
                session=preview_session, collection=collection, computations=computations
            )
            selected_ids, _ = sampling_via_db.select_sample_ids(
                session=preview_session,
                config=config,
                input_sample_ids=input_sample_ids,
                similarity_query_tag_ids=sampling_metadata.get_similarity_query_tag_ids(
                    computations=computations, strategies=config.strategies
                ),
                required_embedding_model_names=sampling_metadata.get_embedding_model_names(
                    computations=computations
                ),
            )
            return selected_ids
    finally:
        session.rollback()
