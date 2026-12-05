from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pytest
from labelformat.model.binary_mask_segmentation import RLEDecoderEncoder
from lightly_modelrepo_client import _transport
from lightly_modelrepo_client._requests import Call
from pytest_mock import MockerFixture
from tritonclient.utils import InferenceServerException

from lightly_studio.assisted_labeling import triton_sam3_provider
from lightly_studio.assisted_labeling.provider import (
    BoxPrompt,
    PointPrompt,
    ProviderError,
    ProviderUnavailableError,
)
from lightly_studio.assisted_labeling.triton_sam3_provider import TritonSam3Provider
from tests.assisted_labeling import helpers

URL = "https://genai-api.lightly.ai/lightly-models"
API_KEY = "test-api-key"
# The number of rows the server pads every image to.
ROWS = 4


class FakeResult:
    """Answers like a tritonclient `InferResult`."""

    def __init__(self, outputs: Mapping[str, np.ndarray]) -> None:
        self._outputs = outputs

    def as_numpy(self, name: str) -> np.ndarray | None:
        return self._outputs.get(name)


class FakeServer:
    """Records the calls of the provider and answers like a lightly-modelrepo-client server."""

    def __init__(self, result: FakeResult, error: Exception | None = None) -> None:
        self._result = result
        self._error = error
        self.calls: list[Call] = []

    def infer(self, call: Call) -> FakeResult:
        self.calls.append(call)
        if self._error is not None:
            raise self._error
        return self._result


class TestTritonSam3Provider:
    def test_unavailable_reason(self, monkeypatch: pytest.MonkeyPatch) -> None:
        provider = TritonSam3Provider()

        monkeypatch.delenv(triton_sam3_provider.TRITON_URL_ENV_VAR, raising=False)
        assert provider.unavailable_reason() == (
            "Set the LIGHTLY_STUDIO_SAM3_TRITON_URL environment variable."
        )
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        assert provider.unavailable_reason() is None

    def test_segment(self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        server = FakeServer(
            result=_build_result(
                masks=[np.array([[1, 0, 0], [0, 0, 0]]), np.array([[0, 0, 0], [0, 1, 1]])],
                scores=[0.9, 0.6],
            )
        )
        connect = mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        predictions = TritonSam3Provider().segment(
            image=helpers.make_image(width=3, height=2),
            prompt=helpers.make_prompt(text="cat", max_masks=2),
        )

        connect.assert_called_once_with(url=URL, api_key=None)
        [call] = server.calls
        assert call.model == "segment_images"
        assert [tensor.name for tensor in call.inputs] == ["ENCODED", "TEXT"]
        assert [prediction.score for prediction in predictions] == pytest.approx([0.9, 0.6])
        assert predictions[1].mask.dtype == np.bool_
        assert predictions[1].mask.tolist() == [[False, False, False], [False, True, True]]

    def test_segment__sends_api_key(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        monkeypatch.setenv(triton_sam3_provider.API_KEY_ENV_VAR, API_KEY)
        server = FakeServer(result=_build_result(masks=[], scores=[]))
        connect = mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        TritonSam3Provider().segment(
            image=helpers.make_image(width=2, height=1),
            prompt=helpers.make_prompt(text="cat", max_masks=2),
        )

        connect.assert_called_once_with(url=URL, api_key=API_KEY)

    def test_segment__one_client_per_thread(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        servers = [FakeServer(result=_build_result(masks=[], scores=[])) for _ in range(2)]
        connect = mocker.patch.object(triton_sam3_provider, "_connect", side_effect=servers)
        provider = TritonSam3Provider()

        def segment_twice() -> None:
            for _ in range(2):
                provider.segment(
                    image=helpers.make_image(width=2, height=1),
                    prompt=helpers.make_prompt(text="cat", max_masks=2),
                )

        segment_twice()
        thread = threading.Thread(target=segment_twice)
        thread.start()
        thread.join()

        assert connect.call_count == 2
        assert [len(server.calls) for server in servers] == [2, 2]

    def test_segment__keeps_at_most_max_masks(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        mask = np.array([[1, 0]])
        server = FakeServer(result=_build_result(masks=[mask, mask, mask], scores=[0.9, 0.8, 0.7]))
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        predictions = TritonSam3Provider().segment(
            image=helpers.make_image(width=2, height=1),
            prompt=helpers.make_prompt(text="cat", max_masks=2),
        )

        assert [prediction.score for prediction in predictions] == pytest.approx([0.9, 0.8])

    def test_segment__server_error(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        server = FakeServer(
            result=_build_result(masks=[], scores=[]),
            error=InferenceServerException(msg="POINTS carries 9 per image, at most 8"),
        )
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        with pytest.raises(ProviderError, match="POINTS carries 9 per image, at most 8"):
            TritonSam3Provider().segment(
                image=helpers.make_image(width=2, height=1),
                prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)]),
            )

    @pytest.mark.parametrize("status", ["401", "403"])
    def test_segment__refused_api_key(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture, status: str
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        server = FakeServer(
            result=_build_result(masks=[], scores=[]),
            error=InferenceServerException(msg="Unauthorized", status=status),
        )
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        with pytest.raises(ProviderError, match="the API key is missing or wrong"):
            TritonSam3Provider().segment(
                image=helpers.make_image(width=2, height=1),
                prompt=helpers.make_prompt(text="cat", max_masks=2),
            )

    def test_segment__unavailable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv(triton_sam3_provider.TRITON_URL_ENV_VAR, raising=False)

        with pytest.raises(ProviderUnavailableError):
            TritonSam3Provider().segment(
                image=helpers.make_image(width=2, height=1),
                prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)]),
            )


def test_build_inputs__one_object() -> None:
    inputs = triton_sam3_provider.build_inputs(
        image=helpers.make_image(width=100, height=50),
        prompt=helpers.make_prompt(
            points=[PointPrompt(x=10, y=5, positive=False)],
            boxes=[BoxPrompt(x_min=20, y_min=10, x_max=60, y_max=40)],
        ),
    )

    assert inputs == {
        "images": [b"image-bytes"],
        "points": [[[0.1, 0.1], [0.2, 0.2], [0.6, 0.8]]],
        "point_labels": [[0, 2, 3]],
    }


def test_build_inputs__instances_with_exemplar_boxes() -> None:
    inputs = triton_sam3_provider.build_inputs(
        image=helpers.make_image(width=100, height=50),
        prompt=helpers.make_prompt(
            boxes=[BoxPrompt(x_min=20, y_min=10, x_max=60, y_max=40)], text="cat", max_masks=16
        ),
    )

    assert inputs == {
        "images": [b"image-bytes"],
        "texts": ["cat"],
        "box_prompts": [[[0.4, 0.5, 0.4, 0.6]]],
    }


def test_to_object_points() -> None:
    points, labels = triton_sam3_provider.to_object_points(
        points=[PointPrompt(x=50, y=25, positive=True), PointPrompt(x=0, y=0, positive=False)],
        boxes=[],
        width=100,
        height=50,
    )

    assert points == [[0.5, 0.5], [0.0, 0.0]]
    assert labels == [1, 0]


def test_to_exemplar_boxes() -> None:
    boxes = triton_sam3_provider.to_exemplar_boxes(
        boxes=[BoxPrompt(x_min=0, y_min=0, x_max=100, y_max=50)], width=100, height=50
    )

    assert boxes == [[0.5, 0.5, 1.0, 1.0]]


def test_parse_predictions__no_instances() -> None:
    result = _build_result(masks=[], scores=[])

    assert triton_sam3_provider.parse_predictions(result=result) == []


def test_connect(mocker: MockerFixture) -> None:
    connect = mocker.patch.object(_transport, "connect")

    triton_sam3_provider._connect(url=URL, api_key=API_KEY)

    connect.assert_called_once_with(
        url=URL, transport=_transport.Transport.HTTP, headers={"X-Gravitee-Api-Key": API_KEY}
    )


def test_connect__without_api_key(mocker: MockerFixture) -> None:
    connect = mocker.patch.object(_transport, "connect")

    triton_sam3_provider._connect(url="localhost:8000", api_key=None)

    connect.assert_called_once_with(
        url="localhost:8000", transport=_transport.Transport.HTTP, headers={}
    )


def _build_result(masks: Sequence[np.ndarray[Any, Any]], scores: Sequence[float]) -> FakeResult:
    """The outputs of `segment_images` for one image, padded to `ROWS` rows like the server."""
    run_counts = np.zeros((1, ROWS), dtype=np.int32)
    padded_scores = np.zeros((1, ROWS), dtype=np.float32)
    runs: list[int] = []
    for row, (mask, score) in enumerate(zip(masks, scores)):
        encoded = RLEDecoderEncoder.encode_row_wise_rle(binary_mask=mask)
        runs.extend(encoded)
        run_counts[0, row] = len(encoded)
        padded_scores[0, row] = score
    height, width = masks[0].shape if masks else (1, 1)
    return FakeResult(
        outputs={
            "MASK_RUNS": np.array(runs, dtype=np.int32),
            "MASK_RUN_COUNTS": run_counts,
            "SCORES": padded_scores,
            "COUNTS": np.array([len(masks)], dtype=np.int32),
            "SIZES": np.array([[height, width]], dtype=np.int32),
        }
    )
