"""Enterprise remote connection for LightlyStudio.

Provides ``connect``, which sends all data access of the Python API to the v1 REST API of a
remote LightlyStudio enterprise instance. It opens no database connection.
"""

from __future__ import annotations

import logging

import httpx

from lightly_studio.assisted_labeling import labeling_model_registry
from lightly_studio.dataset.env import (
    LIGHTLY_STUDIO_API_KEY,
    LIGHTLY_STUDIO_API_URL,
    LIGHTLY_STUDIO_TOKEN,
)
from lightly_studio.embed import embedder_registry
from lightly_studio.transport import active_transport
from lightly_studio.transport.remote import server_compatibility
from lightly_studio.transport.remote.http_transport import HttpTransport

logger = logging.getLogger(__name__)

# A query over a large dataset can take longer than the httpx default of 5 seconds.
_HTTP_CLIENT_TIMEOUT = httpx.Timeout(timeout=60.0, connect=10.0)


def connect(
    api_url: str | None = None,
    token: str | None = None,
    api_key: str | None = None,
) -> None:
    """Connect to a remote LightlyStudio enterprise instance.

    Sends all data access of the Python API to the REST API of the server, with the JWT
    token or the API key in each request. Opens no database connection. Checks first that
    the server and this client are compatible.

    The server does not use the embedders and labeling models that are registered in this
    process. If there are any, a warning is logged.

    Parameters can be passed explicitly or read from environment variables
    ``LIGHTLY_STUDIO_API_URL``, ``LIGHTLY_STUDIO_TOKEN``, or
    ``LIGHTLY_STUDIO_API_KEY``. Each explicit parameter takes precedence over
    its corresponding environment variable.

    Args:
        api_url: Base URL of the LightlyStudio enterprise instance
            (e.g. ``"https://studio.example.com"``). Falls back to the
            ``LIGHTLY_STUDIO_API_URL`` environment variable.
        token: JWT token copied from the LightlyStudio enterprise GUI.
            Falls back to the ``LIGHTLY_STUDIO_TOKEN`` environment variable.
        api_key: API key generated in the LightlyStudio enterprise GUI.
            Falls back to the ``LIGHTLY_STUDIO_API_KEY`` environment variable.

    Raises:
        ValueError: If ``api_url`` is missing, or if both ``token`` and ``api_key``
            are missing/provided together.
        ConnectionError: If the enterprise instance is unreachable.
        PermissionError: If authentication or authorization fails.
        RuntimeError: If the server and this client are not compatible.
    """
    api_url = api_url or LIGHTLY_STUDIO_API_URL
    if token is None:
        token = LIGHTLY_STUDIO_TOKEN
    if api_key is None:
        api_key = LIGHTLY_STUDIO_API_KEY

    if not api_url:
        raise ValueError(
            "api_url is required. Pass it explicitly or set the "
            "LIGHTLY_STUDIO_API_URL environment variable."
        )
    if bool(token) == bool(api_key):
        raise ValueError(
            "Exactly one of token or api_key must be provided. Pass one explicitly or via "
            "LIGHTLY_STUDIO_TOKEN / LIGHTLY_STUDIO_API_KEY environment variables."
        )

    # Strip trailing slash.
    api_url = api_url.rstrip("/")

    _connect_http(api_url=api_url, credential=token or api_key)


def _connect_http(api_url: str, credential: str | None) -> None:
    """Send all data access to the v1 REST API of the server. Open no database connection."""
    # The server logs the changes of this client with the source `sdk`.
    headers = {"X-Action-Source": "sdk"}
    if credential is not None:
        headers["Authorization"] = f"Bearer {credential}"
    client = httpx.Client(base_url=api_url, headers=headers, timeout=_HTTP_CLIENT_TIMEOUT)
    try:
        server_compatibility.check_server_compatibility(client=client)
    except (OSError, RuntimeError, httpx.HTTPError):
        client.close()
        raise
    active_transport.set_transport(transport=HttpTransport(client=client))
    logger.info(f"Connected to LightlyStudio at {api_url} over HTTP.")
    _warn_about_local_registrations()


def _warn_about_local_registrations() -> None:
    """Log a warning for each kind of model that is registered only in this process."""
    if embedder_registry.get_registry().has_registrations():
        logger.warning(
            "The server does not use the embedders that you registered with "
            "`ls.register_default_embedder()`. Ingestion uses the embedding model of the server. "
            "To add embeddings that you computed, ingest with `embed=False` and use "
            "`dataset.add_embeddings()`."
        )
    if labeling_model_registry.get_registry().list_models():
        logger.warning(
            "The server does not use the labeling models that you registered with "
            "`ls.register_labeling_model()`. Use `ls.register_remote_labeling_model()` instead."
        )
