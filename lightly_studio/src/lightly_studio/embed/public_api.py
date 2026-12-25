"""Public API for configuring embedders."""

from __future__ import annotations

from collections.abc import Set
from typing import Any

from lightly_studio_serve.embedder import Capability, Embedder

from lightly_studio.analytics import tracking
from lightly_studio.core.dataset import Dataset
from lightly_studio.embed import embedder_registry
from lightly_studio.transport import active_transport


def register_default_embedder(
    embedder: Embedder,
    for_capabilities: Set[Capability] | None = None,
) -> None:
    """Register an embedder as the default for the capabilities it implements.

    <span class="doc-badge doc-badge--beta">Beta</span>

    Call this in either of two cases:

    - Before creating a dataset, so that ingestion embeds with ``embedder``. This
      draws on the capabilities for the data being added, such as embedding images,
      image crops, or videos.
    - Before starting the GUI, so that search embeds queries with ``embedder``. This
      draws on the capabilities for the query kinds, such as embedding text, or
      images for reverse-image search. Search resolves the embedder by the collection's
      stored embedding space, so ``embedder`` must share that space to take effect.

    An embedder that calls an embedding server, such as one that ``RemoteEmbedder.connect``
    builds, needs the first case only. When ingestion first embeds a collection with it,
    the dataset stores the URL and the API key of the server in plain text. A later
    process, such as ``lightly-studio gui``, then embeds search queries on that server
    with no registration. A server that the dataset already stores for the space is kept.
    To change the URL or the key, use ``register_remote_embedder``.

    After ``ls.connect()``, the function raises an error, because the server does not use the
    embedders of this process. To add embeddings that you computed, use
    ``dataset.add_embeddings()``.

    Args:
        embedder: The embedder to register. Its embedding space is read from
            ``embedder.embedding_space_spec()``.
        for_capabilities: Capabilities for which this embedder becomes the default choice.
            By default, all implemented capabilities are updated. An empty set registers
            the embedder without changing the defaults. Requested capabilities the
            embedder does not implement are ignored.

    Raises:
        ValueError: If the embedder implements no capability, or if it shares a space
            with an embedder the registry already holds but does not match its spec.
        RuntimeError: If the Python client is connected to a remote server.
    """
    if active_transport.is_remote():
        raise RuntimeError(
            "Cannot register a default embedder while the Python client is connected to a "
            "remote server. The server does not use the embedders of this process. To add "
            "embeddings that you computed, use `dataset.add_embeddings()`. If the default "
            "embedding model of the dataset runs on your embedding server, use "
            "`ls.register_remote_embedder()` to embed search queries there."
        )
    embedder_registry.get_registry().register(embedder=embedder, bootstrap_for=for_capabilities)


def register_remote_embedder(dataset: Dataset[Any], url: str, api_key: str | None = None) -> None:
    """Embed search queries of a dataset on a remote embedding server.

    <span class="doc-badge doc-badge--beta">Beta</span>

    The server must produce an embedding space that the dataset already holds embeddings
    in, such as one filled by an embedder registered with ``register_default_embedder``.
    Text and image search in that space then embed the query on the server, starting with
    the next query. If the server embeds image bytes, images that are added to the dataset
    later are embedded on the server too. An embedder registered in this process for the
    same space still serves the capabilities it implements. A server that embeds no images
    leaves the space without image search. The dataset stores ``url`` and ``api_key`` in
    plain text. With a client that is connected to a remote server, the remote server calls
    ``url``, so ``url`` must be reachable from that server.

    A remote embedder that ``register_default_embedder`` registered before the import
    stores its server without this call. Call this function for a space that was filled
    with no stored server, or to change the URL or the key of a server.

    See ``examples/example_remote_embedder.py`` for a runnable example.

    Args:
        dataset: The dataset whose embedding space the server produces.
        url: The base URL of a server that ``lightly_studio_serve.serve`` runs, or of
            another server that speaks the same protocol.
        api_key: The bearer token of the server, or None if the server needs none.

    Raises:
        RemoteEmbedderError: If the server cannot be reached or used, or produces an
            embedding space that the dataset does not hold with the same dimension.
            Nothing is stored then.
    """
    active_transport.get_transport().embeddings.register_remote_embedder(
        dataset_id=dataset.dataset_id, url=url, api_key=api_key
    )
    tracking.track(event=tracking.REMOTE_EMBEDDER_REGISTERED, properties={"source": "sdk"})
