"""Database session for features that only the local transport supports."""

from __future__ import annotations

from sqlmodel import Session

from lightly_studio.database import db_manager
from lightly_studio.transport import active_transport


def persistent_session(feature: str) -> Session:
    """Get the persistent database session for a feature that is not available over HTTP.

    Args:
        feature: The name of the feature for the error message, e.g. "Getting sequences".

    Returns:
        The persistent database session.

    Raises:
        NotImplementedError: If the Python client uses a remote transport.
    """
    if active_transport.is_remote():
        raise NotImplementedError(f"{feature} over HTTP is not supported yet.")
    return db_manager.persistent_session()
