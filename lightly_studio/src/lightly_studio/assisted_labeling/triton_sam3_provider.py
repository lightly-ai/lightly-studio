"""Provider for SAM 3 on a lightly-modelrepo Triton server."""

from __future__ import annotations

import contextlib
import functools
import importlib.util
import logging
import os
import threading
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING

import numpy as np
from labelformat.model.binary_mask_segmentation import RLEDecoderEncoder

from lightly_studio.assisted_labeling.provider import (
    BoxPrompt,
    PointPrompt,
    Prediction,
    ProviderError,
    ProviderImage,
    ProviderUnavailableError,
    SegmentationPrompt,
)

if TYPE_CHECKING:
    from lightly_modelrepo_client._requests import Call, SegmentationInputs
    from lightly_modelrepo_client._responses import Result
    from lightly_modelrepo_client._transport import Server

logger = logging.getLogger(__name__)

TRITON_URL_ENV_VAR = "LIGHTLY_STUDIO_SAM3_TRITON_URL"
MISSING_URL_REASON = f"Set the {TRITON_URL_ENV_VAR} environment variable."
MISSING_EXTRA_REASON = 'Install the triton extra: pip install "lightly-studio[triton]".'
PIPELINE = "segment_images"

# The tracker's prompt encoder reads labels 2 and 3 as the corners of a box.
_NEGATIVE_POINT_LABEL = 0
_POSITIVE_POINT_LABEL = 1
_BOX_TOP_LEFT_LABEL = 2
_BOX_BOTTOM_RIGHT_LABEL = 3


class TritonSam3Provider:
    """Segments images with the `segment_images` pipeline of a lightly-modelrepo server.

    Needs the `triton` extra and the `LIGHTLY_STUDIO_SAM3_TRITON_URL` environment variable,
    for example `localhost:8001`. The provider talks gRPC, because the gRPC client of
    tritonclient is safe to share between threads.

    The provider reads the outputs itself. The parser of lightly-modelrepo-client needs a
    labelformat with `SingleInstanceSegmentation.confidence`, which no release has.
    """

    vendor = "lightly-modelrepo"
    model = PIPELINE

    def __init__(self) -> None:
        """Creates the provider."""
        self._server: Server | None = None
        self._server_lock = threading.Lock()

    def unavailable_reason(self) -> str | None:
        """Returns None if the triton extra is installed and the URL is set, else a reason."""
        if importlib.util.find_spec("lightly_modelrepo_client") is None:
            return MISSING_EXTRA_REASON
        if _read_url() is None:
            return MISSING_URL_REASON
        return None

    def segment(self, image: ProviderImage, prompt: SegmentationPrompt) -> list[Prediction]:
        """Runs SAM 3 on the Triton server and returns the predicted masks."""
        server = self._get_server()
        inputs = build_inputs(image=image, prompt=prompt)
        with _triton_errors_as_provider_errors():
            result = server.infer(call=_build_call(inputs=inputs))
        return parse_predictions(result=result)[: prompt.max_masks]

    def _get_server(self) -> Server:
        with self._server_lock:
            if self._server is None:
                reason = self.unavailable_reason()
                if reason is not None:
                    raise ProviderUnavailableError(reason)
                self._server = _connect(url=os.environ[TRITON_URL_ENV_VAR])
            return self._server


@functools.cache
def get_provider() -> TritonSam3Provider:
    """Returns the shared provider, so that the gRPC connection persists."""
    return TritonSam3Provider()


def is_configured() -> bool:
    """Returns True if the Triton server URL is set."""
    return _read_url() is not None


def build_inputs(image: ProviderImage, prompt: SegmentationPrompt) -> SegmentationInputs:
    """Returns the `segment_images` inputs for one image and its prompts.

    With `max_masks == 1`, the points and the boxes mark one object, and go to the click head
    of the tracker. Otherwise the text finds every instance, and the boxes are exemplars.
    """
    encoded = image.read_bytes()
    if prompt.max_masks == 1:
        points, labels = to_object_points(
            points=prompt.points, boxes=prompt.boxes, width=image.width, height=image.height
        )
        return {"images": [encoded], "points": [points], "point_labels": [labels]}
    inputs: SegmentationInputs = {"images": [encoded], "texts": [prompt.text or ""]}
    if prompt.boxes:
        inputs["box_prompts"] = [
            to_exemplar_boxes(boxes=prompt.boxes, width=image.width, height=image.height)
        ]
    return inputs


def to_object_points(
    points: Sequence[PointPrompt], boxes: Sequence[BoxPrompt], width: int, height: int
) -> tuple[list[list[float]], list[int]]:
    """Returns normalized (x, y) points and their labels. A box becomes its two corners."""
    coordinates = [[point.x / width, point.y / height] for point in points]
    labels = [
        _POSITIVE_POINT_LABEL if point.positive else _NEGATIVE_POINT_LABEL for point in points
    ]
    for box in boxes:
        coordinates.append([box.x_min / width, box.y_min / height])
        coordinates.append([box.x_max / width, box.y_max / height])
        labels.extend([_BOX_TOP_LEFT_LABEL, _BOX_BOTTOM_RIGHT_LABEL])
    return coordinates, labels


def to_exemplar_boxes(boxes: Sequence[BoxPrompt], width: int, height: int) -> list[list[float]]:
    """Returns the boxes as normalized (cx, cy, w, h)."""
    return [
        [
            (box.x_min + box.x_max) / 2 / width,
            (box.y_min + box.y_max) / 2 / height,
            (box.x_max - box.x_min) / width,
            (box.y_max - box.y_min) / height,
        ]
        for box in boxes
    ]


def parse_predictions(result: Result) -> list[Prediction]:
    """Returns the instances of the one image of a `segment_images` result, best first.

    The server pads every image to the same number of rows. `COUNTS` marks the real rows, and
    the runs of the padding rows are empty.
    """
    count = int(_read_output(result=result, name="COUNTS")[0])
    run_counts = _read_output(result=result, name="MASK_RUN_COUNTS")[0, :count]
    scores = _read_output(result=result, name="SCORES")[0, :count]
    height, width = (int(size) for size in _read_output(result=result, name="SIZES")[0])
    runs = _read_output(result=result, name="MASK_RUNS")
    ends = np.cumsum(run_counts)
    starts = ends - run_counts
    return [
        Prediction(
            mask=RLEDecoderEncoder.decode_row_wise_rle(
                rle=[int(run) for run in runs[start:end]], height=height, width=width
            ).astype(np.bool_),
            score=float(score),
        )
        for start, end, score in zip(starts, ends, scores)
    ]


def _read_output(result: Result, name: str) -> np.ndarray:
    output = result.as_numpy(name)
    if output is None:
        raise ProviderError(f"The SAM 3 server returned no {name}.")
    return output


def _build_call(inputs: SegmentationInputs) -> Call:
    # The triton extra is optional, so the client is imported on use.
    from lightly_modelrepo_client import _requests  # noqa: PLC0415

    return _requests.build_segmentation(model=PIPELINE, inputs=inputs)


def _connect(url: str) -> Server:
    from lightly_modelrepo_client import _transport  # noqa: PLC0415

    return _transport.connect(url=url, transport=_transport.Transport.GRPC)


@contextlib.contextmanager
def _triton_errors_as_provider_errors() -> Iterator[None]:
    from tritonclient.utils import InferenceServerException  # noqa: PLC0415

    try:
        yield
    except InferenceServerException as error:
        logger.warning("Triton request failed. Details: %r", error)
        # The server message tells the user which prompt limit the request broke
        raise ProviderError(f"The SAM 3 server rejected the request: {error.message()}") from error


def _read_url() -> str | None:
    return os.environ.get(TRITON_URL_ENV_VAR) or None
