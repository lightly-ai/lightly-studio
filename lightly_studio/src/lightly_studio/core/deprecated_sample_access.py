"""Deprecated access to the database row and the database session of a sample."""

from __future__ import annotations

import warnings
from uuid import UUID

from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import sample_resolver


def get_sample_table(sample_id: UUID) -> SampleTable:
    """Get the database row of a sample with the persistent session.

    Raises:
        NotImplementedError: If the Python client uses a remote transport.
        ValueError: If the sample does not exist.
    """
    _warn_deprecated(name="sample.sample_table")
    sample_table = sample_resolver.get_by_id(
        session=db_manager.persistent_session(), sample_id=sample_id
    )
    if sample_table is None:
        raise ValueError(f"Sample {sample_id} does not exist.")
    return sample_table


def get_session() -> Session:
    """Get the persistent database session.

    Raises:
        NotImplementedError: If the Python client uses a remote transport.
    """
    _warn_deprecated(name="sample.get_object_session()")
    return db_manager.persistent_session()


def _warn_deprecated(name: str) -> None:
    warnings.warn(
        f"{name} is deprecated and will be removed in a future version. "
        "Use the properties and methods of the sample.",
        DeprecationWarning,
        # The caller of the `Sample` property gets the warning.
        stacklevel=4,
    )
