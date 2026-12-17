"""An embedder that calls a server instead of running a model.

``RemoteEmbedder`` is a pure mirror of the wire. It carries what every capability shares,
and one route class per capability adds the one method that the capability names. An
fsspec path, a crop and a PIL image do not cross the wire, so they are not served here.

The capabilities are data of the server. ``connect`` reads ``/v1/describe`` once and
composes the class out of the route classes that the server advertises, so a capability
that the server does not advertise has no method to call.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import TypeVar, cast

import httpx
import numpy as np
from lightly_studio_serve.embedder import (
    Capability,
    Embedder,
    ImageBytesEmbedder,
    TextEmbedder,
    VideoBytesEmbedder,
)
from lightly_studio_serve.protocol import DescribeResponse, EmbeddingsResponse, ServerLimits
from lightly_studio_serve.types import EmbeddingResult, EmbeddingSpaceSpec
from numpy.typing import NDArray

from lightly_studio.embed.remote import batching, composition, connection, url_policy
from lightly_studio.embed.remote.endpoint import RemoteEndpoint
from lightly_studio.embed.remote.errors import (
    RemoteEmbedderBatchTooLargeError,
    RemoteEmbedderCapabilityError,
    RemoteEmbedderError,
    RemoteEmbedderProtocolError,
)
from lightly_studio.embed.remote.timeouts import RemoteTimeouts
from lightly_studio.embed.remote.transport import RemoteTransport

_ItemT = TypeVar("_ItemT")

# The name of the server in the messages of the URL policy.
_SERVER_KIND = "embedding server"


class RemoteEmbedder(Embedder):
    """Embeds by calling a conforming embedding server over HTTP.

    Every method of an embedder becomes one HTTP call, and the answer becomes an
    ``EmbeddingResult``. Nothing else in LightlyStudio changes: a caller asks the registry
    for the capability it needs and calls the method, whether the object behind it runs a
    model in this process or speaks to a server.

    ``ready`` keeps the default of ``True``. The answer of ``/v1/describe`` is read once,
    at construction, so the property could only report a state that has passed. A server
    whose model is still loading answers 503, and the transport waits that out.
    """

    def __init__(
        self,
        transport: RemoteTransport,
        spec: EmbeddingSpaceSpec,
        limits: ServerLimits,
    ) -> None:
        """Embed through ``transport``, against a server of ``spec`` and ``limits``.

        Use ``connect``, which reads ``/v1/describe`` and passes what it learns here. This
        constructor takes the answer as given and validates nothing against the wire.
        """
        self._transport = transport
        self._spec = spec
        self._limits = limits

    @classmethod
    def connect(
        cls,
        client: httpx.Client,
        api_key: str | None = None,
        timeouts: RemoteTimeouts | None = None,
    ) -> RemoteEmbedder:
        """Read ``/v1/describe`` over ``client`` and build the embedder that answers.

        The ``base_url`` of ``client`` names the server, and ``connection.build_client``
        opens one against a URL. That ``base_url`` is the address that the URL policy
        checks, before the first request leaves. The caller owns the client and closes it,
        because an embedder outlives no request of its own: ``EmbedderRegistry`` holds a
        registered embedder for the lifetime of the process.

        The description is read here and not at the first call, because
        ``EmbedderRegistry.register`` reads ``embedding_space_spec()`` as soon as it gets
        the embedder and resolves it by ``isinstance`` from that moment.

        Args:
            client: The client that carries every request.
            api_key: The token to send as ``Authorization: Bearer``, or ``None`` for a
                server that wants none.
            timeouts: The budget of each capability. ``None`` applies
                ``timeouts.DEFAULT_TIMEOUTS``.

        Returns:
            An embedder that implements the interface of every capability that the server
            advertises and this client routes to.

        Raises:
            ValueError: If the URL policy refuses the address of the server, or if the
                client follows redirects.
            RemoteEmbedderError: If the server gives no answer, rejects the token, answers
                a description that the protocol does not allow, or advertises no
                capability that LightlyStudio can use.
        """
        # The address that the requests really go to, checked before one is sent.
        url_policy.check_url(url=str(client.base_url), api_key=api_key, server_kind=_SERVER_KIND)
        url_policy.check_no_redirects(client=client, server_kind=_SERVER_KIND)
        transport = RemoteTransport(client=client, api_key=api_key, timeouts=timeouts)
        description = transport.describe()
        connection.log_if_loading(description=description, client=client)
        return _embedder_for(transport=transport, description=description)

    def embedding_space_spec(self) -> EmbeddingSpaceSpec:
        """Describe the embedding space that the server produces.

        Returns:
            The space that ``/v1/describe`` reported at construction.
        """
        return self._spec

    def remote_endpoint(self) -> RemoteEndpoint | None:
        """Get the address and the token of the server, for a dataset to store.

        A later process builds the embedder again from the stored endpoint with ``connect``,
        and so reaches the server with no registration. A class that a caller wrote by hand,
        or that has a route that a caller added with ``with_route``, names no endpoint.

        Returns:
            The endpoint that every request of the transport carries, or None for a class
            that a build from the endpoint does not compose again.
        """
        # The build from a stored endpoint drops the methods that a caller wrote. For
        # example, a class that adds "a photo of" to each text query loses it after a
        # restart, and search then gives other results with no error. A text route that
        # turns a query into an image is lost too, and text search then fails.
        if not composition.is_rebuildable(cls=type(self)):
            return None
        return self._transport.endpoint()

    def with_route(self, route: type[RemoteEmbedder]) -> RemoteEmbedder:
        """Build an embedder of the same server that also has the methods of ``route``.

        The new embedder uses the transport, the space and the limits of this one. Call this
        method only on an embedder that ``connect`` built.

        Args:
            route: The route class to add to the route classes of this embedder.

        Returns:
            An embedder that ``isinstance`` reports as each route class of this embedder
            and as ``route``.
        """
        composed = cast(
            "type[RemoteEmbedder]",
            composition.composed_class(bases=(*type(self).__bases__, route)),
        )
        return composed(transport=self._transport, spec=self._spec, limits=self._limits)

    def _embed(
        self,
        items: Sequence[_ItemT],
        capability: Capability,
        send: Callable[[list[_ItemT]], EmbeddingsResponse],
        size_of: Callable[[_ItemT], int],
    ) -> EmbeddingResult:
        """Embed one batch in the chunks that the server accepts, and merge the answers.

        Args:
            items: The inputs to embed. An empty batch sends no request.
            capability: The capability that ``send`` carries. It names the route in an
                error message.
            send: The transport method for this input kind.
            size_of: The bytes that one item puts in the body of a request.

        Returns:
            The embeddings and the indices of the inputs they cover.

        Raises:
            RemoteEmbedderError: If a request fails, or if an answer disagrees with what
                ``/v1/describe`` reported.
        """
        rows: list[list[float]] = []
        kept_indices: list[int] = []
        chunks = batching.split_batches(
            items=items,
            max_batch_size=self._limits.max_batch_size,
            max_request_bytes=self._limits.max_request_bytes,
            size_of=size_of,
        )
        for offset, chunk in chunks:
            answers = self._send_split(send=send, chunk=chunk, offset=offset, capability=capability)
            for part_offset, response in answers:
                rows.extend(response.embeddings)
                # A chunk counts its kept indices from its own start.
                kept_indices.extend(part_offset + index for index in response.kept_indices)
        return EmbeddingResult(embeddings=self._to_array(rows=rows), kept_indices=kept_indices)

    def _send_split(
        self,
        send: Callable[[list[_ItemT]], EmbeddingsResponse],
        chunk: list[_ItemT],
        offset: int,
        capability: Capability,
    ) -> Iterator[tuple[int, EmbeddingsResponse]]:
        """Send one chunk. If the server answers 413, send the two halves of the chunk.

        ``split_batches`` only estimates the size of a request, so the server can refuse a
        chunk that is near ``max_request_bytes``.

        Yields:
            Each answer together with the index of its first item in the whole batch, in
            input order.

        Raises:
            RemoteEmbedderBatchTooLargeError: If the server refuses one item as too large.
        """
        try:
            response = self._send(send=send, chunk=chunk, capability=capability)
        except RemoteEmbedderBatchTooLargeError:
            if len(chunk) == 1:
                raise
            middle = len(chunk) // 2
            yield from self._send_split(
                send=send, chunk=chunk[:middle], offset=offset, capability=capability
            )
            yield from self._send_split(
                send=send, chunk=chunk[middle:], offset=offset + middle, capability=capability
            )
            return
        self._check_answer(response=response, item_count=len(chunk))
        yield offset, response

    def _send(
        self,
        send: Callable[[list[_ItemT]], EmbeddingsResponse],
        chunk: list[_ItemT],
        capability: Capability,
    ) -> EmbeddingsResponse:
        """Send one chunk, and name what a refusal of an advertised route means."""
        try:
            return send(chunk)
        except RemoteEmbedderCapabilityError as error:
            refusal = self._dropped_capability(capability=capability)
            if refusal is None:
                raise
            raise refusal from error

    def _dropped_capability(self, capability: Capability) -> RemoteEmbedderError | None:
        """Read ``/v1/describe`` once more and name what the refusal means. Do not loop.

        A second read can only separate a server that dropped the route from one that
        advertises a route it does not serve. The message names no status, because the
        transport reads a 404 and a 501 alike and the cause carries what arrived.

        Returns:
            The error that names the cause, or ``None`` if the second read failed. Such a
            read says nothing about the refusal, so the caller keeps the error it has.
        """
        try:
            description = self._transport.describe()
        except RemoteEmbedderError:
            return None
        if capability in description.capabilities:
            return RemoteEmbedderProtocolError(
                f"The embedding server advertises {capability.value} and refuses to serve it."
            )
        return RemoteEmbedderCapabilityError(
            f"The embedding server no longer serves {capability.value}. Build the embedder "
            f"again to follow the capabilities that it advertises now."
        )

    def _check_answer(self, response: EmbeddingsResponse, item_count: int) -> None:
        """Check the two rules of the protocol that the body cannot show on its own.

        ``EmbeddingsResponse`` holds every rule that the body shows. The identity of the
        space needs ``/v1/describe``, and the number of items needs the request.

        Raises:
            RemoteEmbedderProtocolError: If the answer breaks one of the two rules.
        """
        spec = self._spec
        if response.space_key != spec.space_key or response.dimension != spec.dimension:
            raise RemoteEmbedderProtocolError(
                f"The embedding server answered vectors of {response.space_key!r} with "
                f"dimension {response.dimension}. /v1/describe reported {spec.space_key!r} "
                f"with dimension {spec.dimension}."
            )
        if any(index >= item_count for index in response.kept_indices):
            raise RemoteEmbedderProtocolError(
                f"The embedding server kept the indices {response.kept_indices} of a request "
                f"that carried {item_count} items."
            )

    def _to_array(self, rows: list[list[float]]) -> NDArray[np.float32]:
        """Stack the rows of every chunk into one array.

        A batch where the server kept nothing still has a width, because a caller stacks
        the result with the vectors of other batches.
        """
        if not rows:
            return np.empty((0, self._spec.dimension), dtype=np.float32)
        return np.array(rows, dtype=np.float32)


class _TextRoute(RemoteEmbedder, TextEmbedder):
    """Adds the text capability, which reaches the server as JSON."""

    def embed_text(self, texts: list[str]) -> EmbeddingResult:
        """Embed a batch of text strings on the server."""
        return self._embed(
            items=texts,
            capability=Capability.TEXT,
            send=self._transport.embed_texts,
            size_of=batching.text_size,
        )


class _ImageBytesRoute(RemoteEmbedder, ImageBytesEmbedder):
    """Adds the image-bytes capability, which reaches the server as multipart."""

    def embed_image_bytes(self, images: list[bytes]) -> EmbeddingResult:
        """Embed a batch of encoded images on the server."""
        return self._embed(
            items=images,
            capability=Capability.IMAGE_BYTES,
            send=self._transport.embed_image_bytes,
            size_of=len,
        )


class _VideoBytesRoute(RemoteEmbedder, VideoBytesEmbedder):
    """Adds the video-bytes capability, which reaches the server as multipart."""

    def embed_video_bytes(self, videos: list[bytes]) -> EmbeddingResult:
        """Embed a batch of encoded videos on the server."""
        return self._embed(
            items=videos,
            capability=Capability.VIDEO_BYTES,
            send=self._transport.embed_video_bytes,
            size_of=len,
        )


# The capabilities that this client routes to, each with the route class that serves it.
# `WIRE_CAPABILITIES` is broader: a `DescribeResponse` can legally carry `image_path`,
# which version 1 never requests. A capability that is absent here is ignored, never
# assumed routable. The order of this mapping is the order of the bases, so two servers
# that advertise the same set compose the same class.
_CAPABILITY_TO_BASE: dict[Capability, type[RemoteEmbedder]] = {
    Capability.TEXT: _TextRoute,
    Capability.IMAGE_BYTES: _ImageBytesRoute,
    Capability.VIDEO_BYTES: _VideoBytesRoute,
}
composition.add_rebuildable_routes(routes=_CAPABILITY_TO_BASE.values())


def _embedder_for(
    transport: RemoteTransport,
    description: DescribeResponse,
) -> RemoteEmbedder:
    """Build the embedder of the capabilities that ``description`` advertises.

    Args:
        transport: The transport that carries every request.
        description: What ``GET /v1/describe`` answered.

    Raises:
        RemoteEmbedderCapabilityError: If nothing advertised is usable from LightlyStudio.
    """
    composed = cast(
        "type[RemoteEmbedder]",
        composition.compose_remote_embedder_class(
            capabilities=description.capabilities,
            capability_to_base=_CAPABILITY_TO_BASE,
        ),
    )
    return composed(
        transport=transport,
        spec=EmbeddingSpaceSpec(space_key=description.space_key, dimension=description.dimension),
        limits=description.limits,
    )
