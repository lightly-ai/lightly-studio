"""Provider for SAM 3 on a lightly-modelrepo Triton server."""

from __future__ import annotations

import contextlib
import functools
import importlib.util
import logging
import os
import socket
import threading
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING

import numpy as np
from labelformat.model.binary_mask_segmentation import RLEDecoderEncoder

from lightly_studio.assisted_labeling import image_downscale, image_orientation
from lightly_studio.assisted_labeling.image_orientation import Orientation
from lightly_studio.assisted_labeling.provider import (
    BoxPrompt,
    PointPrompt,
    Prediction,
    ProviderError,
    ProviderImage,
    ProviderNotCalledError,
    ProviderUnavailableError,
    SegmentationPrompt,
)

if TYPE_CHECKING:
    from lightly_modelrepo_client._requests import Call, SegmentationInputs
    from lightly_modelrepo_client._responses import Result
    from lightly_modelrepo_client._transport import Server

logger = logging.getLogger(__name__)

TRITON_URL_ENV_VAR = "LIGHTLY_STUDIO_SAM3_TRITON_URL"
API_KEY_ENV_VAR = "LIGHTLY_STUDIO_SAM3_TRITON_API_KEY"
API_KEY_HEADER = "X-Gravitee-Api-Key"
MISSING_URL_REASON = f"Set the {TRITON_URL_ENV_VAR} environment variable."
INVALID_URL_REASON = f"{TRITON_URL_ENV_VAR} must be host:port or start with http:// or https://."
MISSING_EXTRA_REASON = 'Install the triton extra: pip install "lightly-studio[triton]".'
PIPELINE = "segment_images"

# The prompt limits of the `segment_images` pipeline, for each image.
MAX_POINTS = 8
MAX_BOXES = 8

# The default of tritonclient. lightly-modelrepo-client 0.12.0 does not let callers change it.
NETWORK_TIMEOUT_S = 60.0
TIMEOUT_MESSAGE = f"The SAM 3 server did not answer within {NETWORK_TIMEOUT_S:g} s."

_URL_SCHEMES = {"http", "https"}

_UNKNOWN_STATUS_MESSAGE = "The SAM 3 server could not segment the image."
_REFUSED_KEY_MESSAGE = (
    f"The SAM 3 server refused the request: the API key is missing or wrong. Set {API_KEY_ENV_VAR}."
)
_NOT_READY_MESSAGE = "The SAM 3 server is not available or is starting. Try again in a few minutes."
_STATUS_MESSAGES = {
    "400": "The SAM 3 server did not accept the prompts.",
    "401": _REFUSED_KEY_MESSAGE,
    "403": _REFUSED_KEY_MESSAGE,
    "429": "The SAM 3 server received too many requests. Try again later.",
    "502": _NOT_READY_MESSAGE,
    "503": _NOT_READY_MESSAGE,
    "504": _NOT_READY_MESSAGE,
}

# The tracker's prompt encoder reads labels 2 and 3 as the corners of a box.
_NEGATIVE_POINT_LABEL = 0
_POSITIVE_POINT_LABEL = 1
_BOX_TOP_LEFT_LABEL = 2
_BOX_BOTTOM_RIGHT_LABEL = 3
_POINTS_PER_BOX = 2


class TritonSam3Provider:
    """Segments images with the `segment_images` pipeline of a lightly-modelrepo server.

    Needs the `triton` extra and the `LIGHTLY_STUDIO_SAM3_TRITON_URL` environment variable,
    for example `https://genai-api.lightly.ai/lightly-models` or `localhost:8000`. The provider
    talks HTTP and sends `LIGHTLY_STUDIO_SAM3_TRITON_API_KEY`, if set, in the
    `X-Gravitee-Api-Key` header.

    The blocking HTTP client of tritonclient is not thread-safe. Each thread gets its own
    client, which keeps its connection open between calls.

    The server decodes the image upright by its EXIF orientation. The provider maps the
    prompts and the masks between the two frames. An image with a short side above 1008
    pixels goes as a smaller upright JPEG, because the server uses no more pixels.

    The provider reads the outputs itself. The parser of lightly-modelrepo-client needs a
    labelformat with `SingleInstanceSegmentation.confidence`, which no release has.
    """

    vendor = "lightly-modelrepo"
    model = PIPELINE

    def __init__(self) -> None:
        """Creates the provider."""
        self._thread_servers = _ThreadServers()

    def unavailable_reason(self) -> str | None:
        """Returns None if the triton extra is installed and the URL is valid, else a reason."""
        if importlib.util.find_spec("lightly_modelrepo_client") is None:
            return MISSING_EXTRA_REASON
        url = _read_url()
        if url is None:
            return MISSING_URL_REASON
        if not _has_supported_scheme(url=url):
            return INVALID_URL_REASON
        return None

    def segment(self, image: ProviderImage, prompt: SegmentationPrompt) -> list[Prediction]:
        """Runs SAM 3 on the Triton server and returns the predicted masks."""
        server = self._get_thread_server()
        check_prompt_limits(prompt=prompt)
        encoded = image.read_bytes()
        orientation = image_orientation.read_orientation(data=encoded)
        upload = image_downscale.downscale_for_upload(
            encoded=encoded, width=image.width, height=image.height, orientation=orientation
        )
        inputs = build_inputs(
            encoded=upload.encoded,
            prompt=prompt,
            width=image.width,
            height=image.height,
            orientation=orientation,
        )
        with _triton_errors_as_provider_errors(url=os.environ[TRITON_URL_ENV_VAR]):
            result = _infer(server=server, call=_build_call(inputs=inputs))
        predictions = parse_predictions(
            result=result,
            sent_size=(upload.height, upload.width),
            width=image.width,
            height=image.height,
            orientation=orientation,
        )
        return predictions[: prompt.max_masks]

    def _get_thread_server(self) -> Server:
        if self._thread_servers.server is None:
            reason = self.unavailable_reason()
            if reason is not None:
                raise ProviderUnavailableError(reason)
            self._thread_servers.server = _connect(
                url=os.environ[TRITON_URL_ENV_VAR], api_key=_read_api_key()
            )
        return self._thread_servers.server


class _ThreadServers(threading.local):
    """The Triton client of the current thread."""

    def __init__(self) -> None:
        self.server: Server | None = None


@functools.cache
def get_provider() -> TritonSam3Provider:
    """Returns the shared provider, so that the connections persist."""
    return TritonSam3Provider()


def is_configured() -> bool:
    """Returns True if the Triton server URL is set."""
    return _read_url() is not None


def check_prompt_limits(prompt: SegmentationPrompt) -> None:
    """Raises ProviderNotCalledError if the server does not accept this many prompts."""
    if prompt.max_masks == 1:
        point_count = len(prompt.points) + _POINTS_PER_BOX * len(prompt.boxes)
        if point_count > MAX_POINTS:
            raise ProviderNotCalledError(
                f"The SAM 3 server accepts at most {MAX_POINTS} clicks for each object. "
                f"A box counts as {_POINTS_PER_BOX} clicks."
            )
    elif len(prompt.boxes) > MAX_BOXES:
        raise ProviderNotCalledError(
            f"The SAM 3 server accepts at most {MAX_BOXES} example boxes for each image."
        )


def build_inputs(
    encoded: bytes, prompt: SegmentationPrompt, width: int, height: int, orientation: Orientation
) -> SegmentationInputs:
    """Returns the `segment_images` inputs for one image and its prompts.

    With `max_masks == 1`, the points and the boxes mark one object, and go to the click head
    of the tracker. Otherwise the text finds every instance, and the boxes are exemplars.
    """
    if prompt.max_masks == 1:
        points, labels = to_object_points(
            points=prompt.points,
            boxes=prompt.boxes,
            width=width,
            height=height,
            orientation=orientation,
        )
        return {"images": [encoded], "points": [points], "point_labels": [labels]}
    inputs: SegmentationInputs = {"images": [encoded], "texts": [prompt.text or ""]}
    if prompt.boxes:
        inputs["box_prompts"] = [
            to_exemplar_boxes(
                boxes=prompt.boxes, width=width, height=height, orientation=orientation
            )
        ]
    return inputs


def to_object_points(
    points: Sequence[PointPrompt],
    boxes: Sequence[BoxPrompt],
    width: int,
    height: int,
    orientation: Orientation,
) -> tuple[list[list[float]], list[int]]:
    """Returns normalized upright (x, y) points and their labels. A box becomes two corners."""
    coordinates = [
        image_orientation.orient_point(
            x=point.x / width, y=point.y / height, orientation=orientation
        )
        for point in points
    ]
    labels = [
        _POSITIVE_POINT_LABEL if point.positive else _NEGATIVE_POINT_LABEL for point in points
    ]
    for box in boxes:
        x_min, y_min, x_max, y_max = _orient_box(
            box=box, width=width, height=height, orientation=orientation
        )
        coordinates.extend([[x_min, y_min], [x_max, y_max]])
        labels.extend([_BOX_TOP_LEFT_LABEL, _BOX_BOTTOM_RIGHT_LABEL])
    return coordinates, labels


def to_exemplar_boxes(
    boxes: Sequence[BoxPrompt], width: int, height: int, orientation: Orientation
) -> list[list[float]]:
    """Returns the boxes as normalized upright (cx, cy, w, h)."""
    exemplars = []
    for box in boxes:
        x_min, y_min, x_max, y_max = _orient_box(
            box=box, width=width, height=height, orientation=orientation
        )
        exemplars.append([(x_min + x_max) / 2, (y_min + y_max) / 2, x_max - x_min, y_max - y_min])
    return exemplars


def parse_predictions(
    result: Result, sent_size: tuple[int, int], width: int, height: int, orientation: Orientation
) -> list[Prediction]:
    """Returns the instances of the one image of a `segment_images` result, best first.

    The masks come back in the frame of the stored image, of shape (height, width). The server
    pads every image to the same number of rows. `COUNTS` marks the real rows, and the runs of
    the padding rows are empty.

    Args:
        result: The result of `segment_images` for one image.
        sent_size: The (height, width) of the upright image that the provider sent.
        width: Width of the stored image in pixels.
        height: Height of the stored image in pixels.
        orientation: The EXIF orientation of the stored image.
    """
    server_size = tuple(int(size) for size in _read_output(result=result, name="SIZES")[0])
    if server_size != sent_size:
        raise ProviderError(
            f"The SAM 3 server decoded the image to {server_size[1]}x{server_size[0]} pixels, "
            f"expected {sent_size[1]}x{sent_size[0]}."
        )
    upright_height, upright_width = image_orientation.orient_size(
        width=width, height=height, orientation=orientation
    )
    count = int(_read_output(result=result, name="COUNTS")[0])
    run_counts = _read_output(result=result, name="MASK_RUN_COUNTS")[0, :count]
    scores = _read_output(result=result, name="SCORES")[0, :count]
    runs = _read_output(result=result, name="MASK_RUNS")
    ends = np.cumsum(run_counts)
    starts = ends - run_counts
    return [
        Prediction(
            mask=image_orientation.restore_mask(
                mask=image_downscale.upscale_mask(
                    mask=RLEDecoderEncoder.decode_row_wise_rle(
                        rle=[int(run) for run in runs[start:end]],
                        height=sent_size[0],
                        width=sent_size[1],
                    ).astype(np.bool_),
                    height=upright_height,
                    width=upright_width,
                ),
                orientation=orientation,
            ),
            score=float(score),
        )
        for start, end, score in zip(starts, ends, scores)
    ]


def _orient_box(box: BoxPrompt, width: int, height: int, orientation: Orientation) -> list[float]:
    return image_orientation.orient_box(
        x_min=box.x_min / width,
        y_min=box.y_min / height,
        x_max=box.x_max / width,
        y_max=box.y_max / height,
        orientation=orientation,
    )


def _read_output(result: Result, name: str) -> np.ndarray:
    output = result.as_numpy(name)
    if output is None:
        raise ProviderError(f"The SAM 3 server returned no {name}.")
    return output


def _build_call(inputs: SegmentationInputs) -> Call:
    # The triton extra is optional, so the client is imported on use.
    from lightly_modelrepo_client import _requests  # noqa: PLC0415

    return _requests.build_segmentation(model=PIPELINE, inputs=inputs)


def _connect(url: str, api_key: str | None) -> Server:
    from lightly_modelrepo_client import _transport  # noqa: PLC0415

    headers = {} if api_key is None else {API_KEY_HEADER: api_key}
    return _transport.connect(url=url, transport=_transport.Transport.HTTP, headers=headers)


def _infer(server: Server, call: Call) -> Result:
    from geventhttpclient.response import HTTPConnectionClosed  # noqa: PLC0415

    try:
        return server.infer(call=call)
    except (HTTPConnectionClosed, ConnectionResetError, BrokenPipeError):
        # The server can close a connection that was idle. Inference changes nothing on the
        # server, so one more try on a new connection is safe.
        logger.info("The SAM 3 server closed the connection. Sending the request again.")
        return server.infer(call=call)


@contextlib.contextmanager
def _triton_errors_as_provider_errors(url: str) -> Iterator[None]:
    from geventhttpclient.response import HTTPParseError  # noqa: PLC0415
    from tritonclient.utils import InferenceServerException  # noqa: PLC0415

    unreachable_message = f"Could not reach the SAM 3 server at {url}."
    try:
        yield
    except InferenceServerException as error:
        logger.warning(
            "The SAM 3 server failed with status %s: %s", error.status(), error.message()
        )
        message = _STATUS_MESSAGES.get(error.status(), _UNKNOWN_STATUS_MESSAGE)
        raise ProviderError(message) from error
    except (ConnectionRefusedError, socket.gaierror) as error:
        logger.warning("Could not connect to the SAM 3 server at %s: %s", url, error)
        raise ProviderNotCalledError(unreachable_message) from error
    except TimeoutError as error:
        logger.warning("The SAM 3 server at %s did not answer: %s", url, error)
        raise ProviderError(TIMEOUT_MESSAGE) from error
    except (OSError, HTTPParseError) as error:
        logger.warning("The connection to the SAM 3 server at %s failed: %r", url, error)
        raise ProviderError(unreachable_message) from error


def _has_supported_scheme(url: str) -> bool:
    scheme, separator, _ = url.partition("://")
    return not separator or scheme.lower() in _URL_SCHEMES


def _read_url() -> str | None:
    return os.environ.get(TRITON_URL_ENV_VAR) or None


def _read_api_key() -> str | None:
    return os.environ.get(API_KEY_ENV_VAR) or None
