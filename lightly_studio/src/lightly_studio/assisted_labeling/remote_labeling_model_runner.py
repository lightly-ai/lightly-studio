"""Runs a labeling model on a server that speaks the labeling protocol.

The server is one that ``lightly_studio_serve.serve(labeling_model=...)`` runs, or another
server that speaks the same protocol. The wire models come from
``lightly_studio_serve.labeling_protocol``, so the two halves cannot drift.
"""

from __future__ import annotations

import logging
from typing import TypeVar

import httpx
from lightly_studio_serve import labeling_protocol, protocol
from lightly_studio_serve.labeling import ModelTask, PredictedAnnotation
from lightly_studio_serve.labeling_protocol import LabelingDescribeResponse, PredictionsResponse
from pydantic import BaseModel, ValidationError

from lightly_studio.api.routes.api import status
from lightly_studio.assisted_labeling.provider import (
    ProviderError,
    ProviderImage,
    ProviderNotCalledError,
    ProviderUnavailableError,
)
from lightly_studio.embed.remote import url_policy

# The time to open a connection. A server that does not accept one inside it is down.
_CONNECT_SECONDS = 3.0
# The describe endpoint carries no payload.
_DESCRIBE_TIMEOUT = httpx.Timeout(timeout=10.0, connect=_CONNECT_SECONDS)
# One forward pass over one image. A user waits for the answer in the GUI.
_PREDICT_TIMEOUT = httpx.Timeout(timeout=120.0, connect=_CONNECT_SECONDS)

_MAX_DETAIL_LENGTH = 200

# The name of the server in the messages of the URL policy.
_SERVER_KIND = "labeling server"

# The error and its message for each status that the protocol gives a meaning. API callers
# see the message, so it holds no text of the server.
_STATUS_ERRORS: dict[int, tuple[type[Exception], str]] = {
    status.HTTP_STATUS_UNAUTHORIZED: (
        ProviderUnavailableError,
        "The labeling server rejects the API key.",
    ),
    status.HTTP_STATUS_FORBIDDEN: (
        ProviderUnavailableError,
        "The labeling server rejects the API key.",
    ),
    protocol.STATUS_PAYLOAD_TOO_LARGE: (
        ProviderNotCalledError,
        "The request is larger than the labeling server accepts.",
    ),
    labeling_protocol.STATUS_UNUSABLE_INPUT: (
        ProviderNotCalledError,
        "The labeling server cannot decode the image.",
    ),
    status.HTTP_STATUS_TOO_MANY_REQUESTS: (
        ProviderUnavailableError,
        "The labeling server is busy. Try again later.",
    ),
    status.HTTP_STATUS_SERVICE_UNAVAILABLE: (
        ProviderUnavailableError,
        "The labeling server is not ready. Try again later.",
    ),
}

_WireModelT = TypeVar("_WireModelT", bound=BaseModel)

logger = logging.getLogger(__name__)


class RemoteLabelingModelError(RuntimeError):
    """Raised when a labeling server cannot be connected.

    The server gives no answer, rejects the API key, speaks another protocol, or has an
    address that the URL policy refuses.
    """


class RemoteLabelingModelRunner:
    """Runs the labeling model of one server. Implements ``LabelingModelRunner``."""

    def __init__(
        self,
        client: httpx.Client,
        base_url: httpx.URL,
        api_key: str | None,
        description: LabelingDescribeResponse,
    ) -> None:
        """Run the model that ``description`` describes on the server at ``base_url``.

        Use ``connect``, which checks ``base_url`` and reads the description from the server.
        """
        self._client = client
        # `_url` joins a path as a relative one, which replaces the last segment of a base path
        # without a trailing slash. `httpx.Client` adds the slash to its `base_url` the same way.
        has_trailing_slash = base_url.path.endswith("/")
        self._base_url = (
            base_url if has_trailing_slash else base_url.copy_with(path=f"{base_url.path}/")
        )
        self._api_key = api_key
        self._description = description

    @classmethod
    def connect(cls, client: httpx.Client, api_key: str | None = None) -> RemoteLabelingModelRunner:
        """Read ``/v1/labeling/describe`` over ``client`` and build the runner.

        The ``base_url`` of ``client`` names the server. The caller owns the client and
        closes it.

        Args:
            client: The client that carries every request.
            api_key: The token to send as ``Authorization: Bearer``, or ``None`` for a
                server that wants none.

        Raises:
            RemoteLabelingModelError: If the URL holds a user name or a password, the URL
                policy refuses the address, the client follows redirects, the server gives
                no answer, rejects the token, or answers a description that the protocol
                does not allow.
        """
        # Every request goes to this address, also if the caller changes the client later.
        base_url = client.base_url
        # httpx sends the user and the password of the URL as Basic auth, in place of the
        # bearer token. The message does not repeat the URL, because it holds the password.
        if base_url.userinfo:
            raise RemoteLabelingModelError(
                "The labeling server URL must not hold a user name or a password. "
                "Give the token as api_key."
            )
        try:
            url_policy.check_url(url=str(base_url), api_key=api_key, server_kind=_SERVER_KIND)
            url_policy.check_no_redirects(client=client, server_kind=_SERVER_KIND)
        except ValueError as error:
            raise RemoteLabelingModelError(
                f"The labeling server URL {str(base_url)!r} is refused: {error}"
            ) from error
        try:
            description = _describe(client=client, base_url=base_url, api_key=api_key)
        except (ProviderError, ProviderUnavailableError) as error:
            raise RemoteLabelingModelError(str(error)) from error
        return cls(client=client, base_url=base_url, api_key=api_key, description=description)

    @property
    def model_id(self) -> str:
        """Unique ID of the model."""
        return self._description.model_id

    @property
    def task(self) -> ModelTask:
        """The kind of annotations that the model predicts."""
        return self._description.task

    @property
    def class_names(self) -> list[str]:
        """Names of the annotation classes that the model can predict."""
        return self._description.class_names

    def close(self) -> None:
        """Close the client of the runner."""
        self._client.close()

    def predict(self, image: ProviderImage, threshold: float) -> list[PredictedAnnotation]:
        """Send the image file to the server and return its predictions.

        Raises:
            NotFoundError: If the image file cannot be read.
            ProviderUnavailableError: If the server gives no answer, rejects the token,
                is busy, or still loads its model.
            ProviderNotCalledError: If the request is larger than the server accepts, or
                the server cannot decode the image.
            ProviderError: If the server fails, or answers a body that the protocol does
                not allow.
        """
        image_bytes = image.read_bytes()
        request = self._client.build_request(
            method="POST",
            url=_url(base_url=self._base_url, path=labeling_protocol.LABELING_PREDICT_PATH),
            files={labeling_protocol.IMAGE_FIELD_NAME: (image.file_name, image_bytes)},
            # `float` first: NumPy 2 writes `np.float64(0.5)` for a NumPy float.
            data={labeling_protocol.THRESHOLD_FIELD_NAME: str(float(threshold))},
            timeout=_PREDICT_TIMEOUT,
        )
        _set_authorization(request=request, api_key=self._api_key)
        max_request_bytes = self._description.limits.max_request_bytes
        if int(request.headers["Content-Length"]) > max_request_bytes:
            raise ProviderNotCalledError(
                f"The image {image.file_name!r} is larger than one request to the labeling "
                f"server can be ({max_request_bytes} bytes)."
            )
        response = _send(client=self._client, request=request)
        body = _validate(model=PredictionsResponse, body=_read_json(response=response))
        if body.model_id != self.model_id:
            logger.warning(
                "The labeling server answered for the model %r, expected %r.",
                body.model_id,
                self.model_id,
            )
            raise ProviderError(
                f"The labeling server answered for a model other than {self.model_id!r}. "
                "Register the server again."
            )
        try:
            return [
                labeling_protocol.from_wire_prediction(
                    prediction=prediction, width=image.width, height=image.height
                )
                for prediction in body.predictions
            ]
        except ValueError as error:
            raise ProviderError(
                f"The labeling server answered a mask that is not valid: {error}"
            ) from error

    def predict_batch(
        self, images: list[ProviderImage], threshold: float
    ) -> list[list[PredictedAnnotation]]:
        """Send one request for each image and return the predictions in order.

        Raises:
            The same errors as `predict`.
        """
        # TODO(Nauryzbay, 12/2026): Send a batch in one request when the protocol allows it.
        return [self.predict(image=image, threshold=threshold) for image in images]


def _url(base_url: httpx.URL, path: str) -> httpx.URL:
    """Join a path of the protocol to the server address that ``connect`` checked.

    The URL is absolute, so a later change to the ``base_url`` of the lent client does not
    apply. The path joins as a relative one, which keeps a path prefix of ``base_url``.
    """
    return base_url.join(path.lstrip("/"))


def _set_authorization(request: httpx.Request, api_key: str | None) -> None:
    """Give a request the token of the runner, and no other token.

    The token goes on the request, not on the client: the caller owns the client, and a
    runner must not put a token on a client that it was lent. A default ``Authorization``
    header of that client must not reach the server either.
    """
    request.headers.pop("Authorization", None)
    if api_key is not None:
        request.headers["Authorization"] = f"Bearer {api_key}"


def _describe(
    client: httpx.Client, base_url: httpx.URL, api_key: str | None
) -> LabelingDescribeResponse:
    """Read what the server reports about its labeling model."""
    request = client.build_request(
        method="GET",
        url=_url(base_url=base_url, path=labeling_protocol.LABELING_DESCRIBE_PATH),
        timeout=_DESCRIBE_TIMEOUT,
    )
    _set_authorization(request=request, api_key=api_key)
    body = _read_json(response=_send(client=client, request=request))
    # Before the model, not after it. See `_check_protocol_version`.
    _check_protocol_version(body=body)
    return _validate(model=LabelingDescribeResponse, body=body)


def _send(client: httpx.Client, request: httpx.Request) -> httpx.Response:
    """Send one request, and turn a failure into an error of the provider interface.

    The messages hold no text of the server and not its URL, because API callers see them.
    The log gets both. The URL in the log is the one of the request, which ``_url`` builds
    from the address that ``connect`` checked.

    Raises:
        ProviderUnavailableError: If the server gives no answer, rejects the token, is busy,
            or still loads its model.
        ProviderNotCalledError: If the request is larger than the server accepts, or the
            server cannot decode the image.
        ProviderError: If the server answers any other status than 200, for example a
            redirect.
    """
    try:
        # The `auth` and the redirects of a lent client do not apply. A redirect can carry the
        # image and the token to an address that the URL policy did not check.
        response = client.send(request, auth=None, follow_redirects=False)
    except httpx.HTTPError as error:
        logger.warning("The labeling server at %s gives no answer: %r", request.url, error)
        raise ProviderUnavailableError(
            f"The labeling server gives no answer: {type(error).__name__}."
        ) from error
    if response.status_code == status.HTTP_STATUS_OK:
        return response
    logger.warning(
        "The labeling server at %s answered %s: %s",
        request.url,
        response.status_code,
        _detail(response=response),
    )
    error_type, message = _STATUS_ERRORS.get(
        response.status_code,
        (
            ProviderError,
            f"The labeling server answered {response.status_code}. See the server log.",
        ),
    )
    raise error_type(message)


def _read_json(response: httpx.Response) -> object:
    """Read the body of an answer as JSON, whatever shape it has.

    Raises:
        ProviderError: If the body is not JSON.
    """
    try:
        return response.json()
    except ValueError as error:
        raise ProviderError(
            "The labeling server answered a body that is not JSON. "
            "Check that the URL names a labeling server."
        ) from error


def _validate(model: type[_WireModelT], body: object) -> _WireModelT:
    """Read a JSON body as a wire model.

    Raises:
        ProviderError: If the body is not what the protocol allows.
    """
    try:
        return model.model_validate(body)
    except ValidationError as error:
        raise ProviderError(
            f"The labeling server answered a body that is not a {model.__name__}. "
            "Check that the URL names a labeling server."
        ) from error


def _check_protocol_version(body: object) -> None:
    """Check that the server speaks the major version that this client reads.

    The check reads the raw body, because it runs before the model does. A server of
    another major version can answer a body of another shape, and the model would then
    fail on the fields and not on the version. A body that carries no version reaches the
    model, which holds the default.

    Raises:
        ProviderError: If the major versions are different.
    """
    served = body.get("protocol_version") if isinstance(body, dict) else None
    if not isinstance(served, str):
        return
    if served.partition(".")[0] != protocol.PROTOCOL_VERSION.partition(".")[0]:
        raise ProviderError(
            f"The labeling server speaks protocol {served!r}. "
            f"This LightlyStudio reads {protocol.PROTOCOL_VERSION!r}."
        )


def _detail(response: httpx.Response) -> str:
    """Read the message of an error answer, short enough for one line of the log."""
    try:
        body = response.json()
    except ValueError:
        body = None
    detail = body.get("detail") if isinstance(body, dict) else None
    text = (str(detail) if detail is not None else response.text).strip()
    return text[:_MAX_DETAIL_LENGTH]
