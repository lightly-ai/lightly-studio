"""Registry that maps embedding spaces to embedders.

Holds at most one embedder per ``space_key``. Callers look up an embedder by the
interface of the capability they need with ``get_embedder``, which returns the space's
embedder only when it implements that capability, else a ``NoEmbedderReason`` that tells why.

A lookup that gets the stored configuration of a space also resolves an embedder that
nobody registered: it builds the one the configuration names.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Set
from enum import Enum
from typing import TypeVar
from uuid import UUID

from lightly_studio_serve.embedder import (
    Capability,
    Embedder,
    ImageBytesEmbedder,
    ImageCropPathEmbedder,
    ImagePathEmbedder,
    ImagePILEmbedder,
    TextEmbedder,
    VideoPathEmbedder,
)

from lightly_studio.embed import embedder_config
from lightly_studio.embed.embedder_config import EmbedderConfig
from lightly_studio.embed.remote import local_routes
from lightly_studio.embed.remote.errors import RemoteEmbedderCapabilityError, RemoteEmbedderError

logger = logging.getLogger(__name__)

_EmbedderT = TypeVar("_EmbedderT", bound=Embedder)

_CAPABILITY_TO_TYPE = {
    Capability.IMAGE_PATH: ImagePathEmbedder,
    Capability.IMAGE_CROP_PATH: ImageCropPathEmbedder,
    Capability.VIDEO_PATH: VideoPathEmbedder,
    Capability.IMAGE_PIL: ImagePILEmbedder,
    Capability.TEXT: TextEmbedder,
    Capability.IMAGE_BYTES: ImageBytesEmbedder,
}
_TYPE_TO_CAPABILITY = {cls: capability for capability, cls in _CAPABILITY_TO_TYPE.items()}
_MOBILECLIP_SPACE_KEY = "mobileclip_s0"
_PERCEPTION_ENCODER_SPACE_KEY = "PE-Core-T16-384"
_BUILTIN_SPACE_KEYS = frozenset({_MOBILECLIP_SPACE_KEY, _PERCEPTION_ENCODER_SPACE_KEY})
# How long a configuration that could not be built is remembered as unusable.
_REMOTE_RETRY_DELAY_SECONDS = 30.0
_INITIAL_BOOTSTRAP_SPACES = {
    Capability.IMAGE_PATH: _MOBILECLIP_SPACE_KEY,
    Capability.IMAGE_CROP_PATH: _MOBILECLIP_SPACE_KEY,
    Capability.VIDEO_PATH: _PERCEPTION_ENCODER_SPACE_KEY,
    Capability.IMAGE_PIL: _PERCEPTION_ENCODER_SPACE_KEY,
    Capability.IMAGE_BYTES: _MOBILECLIP_SPACE_KEY,
}


class NoEmbedderReason(Enum):
    """Why a lookup in the registry found no embedder."""

    UNAVAILABLE = "unavailable"
    """No embedder serves the space at this time. A later lookup can succeed."""

    LACKS_CAPABILITY = "lacks_capability"
    """The embedder of the space does not have the capability."""


class EmbedderRegistry:
    """Stores at most one embedder per embedding space.

    An embedder can provide several capabilities. The registry keeps one embedder
    per ``space_key``; registering another embedder for the same space replaces
    it. ``get_embedder`` returns the space's embedder only when it implements the
    requested capability, else a ``NoEmbedderReason`` that tells why.

    Calling ``get_embedder`` without a ``space_key`` selects that capability's bootstrap
    space. Initially, MobileCLIP and Perception Encoder serve as default bootstraps
    for preselected capabilities. Bootstraps are updated when a custom embedder is registered.

    Calling ``get_embedder`` with the stored ``config`` of a space adds a third source, and the
    three rank per capability: a registration wins for the capabilities it implements,
    a configuration wins over a built-in.
    A registration is process-global and keyed on the space alone, while a configured
    embedder is cached per dataset, because the same space key in two datasets can name
    two backends.

    Caches are guarded by ``_lock``. An embedder is built outside it, under a lock per space.
    """

    def __init__(self) -> None:
        """Create a registry with the built-in bootstrap choices."""
        self._space_key_to_embedder: dict[str, Embedder] = {}
        self._space_key_to_builtin: dict[str, Embedder] = {}
        self._config_to_embedder: dict[tuple[UUID, str], tuple[EmbedderConfig, Embedder]] = {}
        self._config_to_failure: dict[
            tuple[UUID, str], tuple[EmbedderConfig, float, NoEmbedderReason]
        ] = {}
        self._bootstrap_spaces = dict(_INITIAL_BOOTSTRAP_SPACES)
        self._registered_bootstraps: set[Capability] = set()
        self._build_locks: dict[tuple[UUID | None, str], threading.Lock] = {}
        self._lock = threading.Lock()

    def register(
        self,
        embedder: Embedder,
        bootstrap_for: Set[Capability] | None = None,
    ) -> None:
        """Register an embedder for its embedding space.

        The embedding space is read from ``embedder.embedding_space_spec()``. If an
        embedder is already registered for the same space, it is replaced. A remote
        embedder that ``RemoteEmbedder.connect`` built and that embeds image bytes also
        gets the image-path, the image-crop-path and the PIL-image capabilities.

        Args:
            embedder: The embedder to register.
            bootstrap_for: Capabilities for which this embedder becomes the bootstrap
                choice. By default, all implemented capabilities are updated. An empty
                set leaves the bootstrap choices unchanged. Requested capabilities
                the embedder does not implement are ignored.

        Raises:
            ValueError: If the embedder implements no capability, or if it shares
                a ``space_key`` with an embedder the registry already holds, registered
                or built-in, but does not match its spec.
        """
        embedder = local_routes.with_local_routes(embedder=embedder)
        spec = embedder.embedding_space_spec()
        space_key = spec.space_key
        capabilities = _capabilities_of(embedder=embedder)
        if not capabilities:
            raise ValueError(f"Embedder {type(embedder).__name__!r} implements no capability.")
        with self._lock:
            registered = self._space_key_to_embedder.get(space_key)
            held = registered or self._space_key_to_builtin.get(space_key)
            if held is not None:
                held_spec = held.embedding_space_spec()
                if held_spec != spec:
                    raise ValueError(
                        f"Embedding space {space_key!r} is already in use as "
                        f"{held_spec}, cannot register the incompatible {spec}."
                    )
            if registered is not None:
                logger.warning("Replacing embedder for space %r.", space_key)
            self._space_key_to_embedder[space_key] = embedder
            self._set_bootstrap_defaults(
                space_key=space_key,
                capabilities=capabilities,
                bootstrap_for=bootstrap_for,
            )

    def get_embedder(
        self,
        embedder_type: type[_EmbedderT],
        space_key: str | None = None,
        config: EmbedderConfig | None = None,
    ) -> _EmbedderT | NoEmbedderReason:
        """Get the space's embedder if it is an instance of ``embedder_type``, else why not.

        Args:
            embedder_type: The embedder interface of the needed capability, such as
                ``TextEmbedder``.
            space_key: The space to get the embedder of. None selects the bootstrap space
                of the capability.
            config: The stored configuration of the space, None when there is none.

        Returns:
            The embedder of the space, or why no source has one with the capability.

        Raises:
            ValueError: If ``embedder_type`` is not the interface of a capability.
        """
        capability = _TYPE_TO_CAPABILITY.get(embedder_type)
        if capability is None:
            raise ValueError(f"{embedder_type.__name__!r} is not an embedder capability type.")
        embedder = self._resolve(space_key=space_key, capability=capability, config=config)
        if isinstance(embedder, NoEmbedderReason):
            return embedder
        if isinstance(embedder, embedder_type):
            return embedder
        return NoEmbedderReason.LACKS_CAPABILITY

    def has_space(self, space_key: str) -> bool:
        """Report whether a registered or a built-in embedder serves the space."""
        with self._lock:
            return space_key in self._space_key_to_embedder or space_key in _BUILTIN_SPACE_KEYS

    def has_registrations(self) -> bool:
        """Report whether an embedder is registered. A built-in embedder is not a registration."""
        with self._lock:
            return bool(self._space_key_to_embedder)

    def has_registered_bootstrap(self, embedder_type: type[Embedder]) -> bool:
        """Report whether a registration set the bootstrap space of a capability.

        A built-in bootstrap space is not a registration.

        Args:
            embedder_type: The embedder interface of the capability, such as
                ``ImageCropPathEmbedder``.

        Raises:
            ValueError: If ``embedder_type`` is not the interface of a capability.
        """
        capability = _TYPE_TO_CAPABILITY.get(embedder_type)
        if capability is None:
            raise ValueError(f"{embedder_type.__name__!r} is not an embedder capability type.")
        with self._lock:
            return capability in self._registered_bootstraps

    def preload_builtin_embedders(self) -> None:
        """Load and cache the built-in bootstrap embedders.

        Enterprise deployments call this to cache the weights ahead of first use.
        """
        for capability in self._bootstrap_spaces:
            self._resolve(space_key=None, capability=capability, config=None)

    def _resolve(
        self, space_key: str | None, capability: Capability, config: EmbedderConfig | None
    ) -> Embedder | NoEmbedderReason:
        """Resolve the embedder of a space from a registration, a configuration or a built-in.

        Args:
            space_key: The space to resolve. None selects the bootstrap space of the
                capability, and a ``config`` names its own space.
            capability: The capability the caller needs. It selects the bootstrap space.
            config: The stored configuration of the space, used only when no embedder
                registered for it implements the capability.

        Returns:
            The embedder of the space, or why no source has one. The embedder can lack
            the capability.
        """
        if config is not None:
            space_key = config.space_key
            if config.url is None:
                config = None
        with self._lock:
            if space_key is None:
                space_key = self._bootstrap_spaces.get(capability)
            if space_key is None:
                return NoEmbedderReason.UNAVAILABLE
            embedder = self._cached_embedder(
                space_key=space_key, capability=capability, config=config
            )
            if embedder is not None:
                return embedder
            build_lock = self._build_locks.setdefault(
                _build_key(space_key=space_key, config=config), threading.Lock()
            )
        with build_lock:
            with self._lock:
                embedder = self._cached_embedder(
                    space_key=space_key, capability=capability, config=config
                )
                if embedder is not None:
                    return embedder
            if config is not None:
                self._build_from_config(config=config)
            else:
                self._build_builtin(space_key=space_key)
        with self._lock:
            embedder = self._cached_embedder(
                space_key=space_key, capability=capability, config=config
            )
        return NoEmbedderReason.UNAVAILABLE if embedder is None else embedder

    def _cached_embedder(
        self, space_key: str, capability: Capability, config: EmbedderConfig | None
    ) -> Embedder | NoEmbedderReason | None:
        """Get the cached embedder of the space. Needs ``_lock``.

        The registered embedder comes first. Without ``config``, the built-in embedder
        comes next. With ``config``, the embedder built from ``config`` comes next. It also
        replaces a registered embedder that lacks the capability. The built embedder must
        match ``config``, so a changed URL or API key misses.

        Returns:
            - The cached embedder, if there is one.
            - Else, if ``config`` failed inside the retry window, the reason of the failure.
            - Else None. Then the caller must build the embedder.
        """
        registered = self._space_key_to_embedder.get(space_key)
        if registered is not None and (
            config is None or isinstance(registered, _CAPABILITY_TO_TYPE[capability])
        ):
            return registered
        if config is None:
            return self._space_key_to_builtin.get(space_key)
        cached = self._config_to_embedder.get((config.dataset_id, config.space_key))
        if cached is not None:
            cached_config, cached_embedder = cached
            if cached_config == config:
                return cached_embedder
        return self._recent_failure(config=config)

    def _recent_failure(self, config: EmbedderConfig) -> NoEmbedderReason | None:
        """Get why the configuration failed inside the retry window, else None. Needs ``_lock``."""
        failure = self._config_to_failure.get((config.dataset_id, config.space_key))
        if failure is None:
            return None
        failed_config, failed_at, reason = failure
        if failed_config != config:
            return None
        if time.monotonic() - failed_at >= _REMOTE_RETRY_DELAY_SECONDS:
            return None
        return reason

    def _build_from_config(self, config: EmbedderConfig) -> None:
        """Build the embedder of a configuration and cache it, or cache the failure."""
        # TODO(Iunir, 09/2026): Close the client of a replaced embedder when the remote
        # embedder gains a teardown hook.
        key = (config.dataset_id, config.space_key)
        try:
            embedder = local_routes.with_local_routes(
                embedder=embedder_config.build_remote(config=config)
            )
        except RemoteEmbedderError as error:
            logger.warning(
                "Cannot use the embedding server at %s for space %r.",
                config.url,
                config.space_key,
                exc_info=True,
            )
            with self._lock:
                self._config_to_failure[key] = (
                    config,
                    time.monotonic(),
                    NoEmbedderReason.LACKS_CAPABILITY
                    if isinstance(error, RemoteEmbedderCapabilityError)
                    else NoEmbedderReason.UNAVAILABLE,
                )
            return
        with self._lock:
            self._config_to_embedder[key] = (config, embedder)
            self._config_to_failure.pop(key, None)

    def _build_builtin(self, space_key: str) -> None:
        """Load the built-in embedder of a space and cache it apart from the registrations."""
        embedder = _load_builtin_embedder(space_key=space_key)
        if embedder is None:
            return
        with self._lock:
            self._space_key_to_builtin[space_key] = embedder

    def _set_bootstrap_defaults(
        self,
        space_key: str,
        capabilities: set[Capability],
        bootstrap_for: Set[Capability] | None,
    ) -> None:
        """Set the space as the bootstrap default for requested capabilities it supports.

        A capability whose bootstrap space now has an embedder without it is no longer a
        registered bootstrap.
        """
        defaults = (
            capabilities if bootstrap_for is None else capabilities.intersection(bootstrap_for)
        )
        for capability in defaults:
            self._bootstrap_spaces[capability] = space_key
        self._registered_bootstraps.update(defaults)
        self._registered_bootstraps -= {
            capability
            for capability in self._registered_bootstraps - capabilities
            if self._bootstrap_spaces.get(capability) == space_key
        }


_registry = EmbedderRegistry()


def get_registry() -> EmbedderRegistry:
    """Return the process-wide embedder registry."""
    return _registry


def _capabilities_of(embedder: Embedder) -> set[Capability]:
    """Get the capabilities an embedder implements, inferred from its type."""
    return {
        capability for capability, cls in _CAPABILITY_TO_TYPE.items() if isinstance(embedder, cls)
    }


def _build_key(space_key: str, config: EmbedderConfig | None) -> tuple[UUID | None, str]:
    """Get the build lock key: per dataset for a configuration, per space for a built-in."""
    if config is not None:
        return (config.dataset_id, config.space_key)
    return (None, space_key)


def _load_builtin_embedder(space_key: str) -> Embedder | None:
    """Construct the built-in embedder for a known space key."""
    if space_key == _MOBILECLIP_SPACE_KEY:
        from lightly_studio.embed.mobileclip_embedder import MobileCLIPEmbedder  # noqa: PLC0415

        return MobileCLIPEmbedder()
    if space_key == _PERCEPTION_ENCODER_SPACE_KEY:
        from lightly_studio.embed.perception_encoder_embedder import (  # noqa: PLC0415
            PerceptionEncoderEmbedder,
        )

        return PerceptionEncoderEmbedder()
    return None
