from __future__ import annotations

import io
import socket
import threading
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest
from labelformat.model.binary_mask_segmentation import RLEDecoderEncoder
from PIL import ExifTags, Image
from pytest_mock import MockerFixture

from lightly_studio.assisted_labeling import image_orientation, triton_sam3_provider
from lightly_studio.assisted_labeling.provider import (
    BoxPrompt,
    PointPrompt,
    ProviderError,
    ProviderImage,
    ProviderNotCalledError,
    ProviderUnavailableError,
)
from lightly_studio.assisted_labeling.triton_sam3_provider import TritonSam3Provider
from tests.assisted_labeling import helpers

if TYPE_CHECKING:
    from lightly_modelrepo_client._requests import Call

# The triton extra is optional.
_transport = pytest.importorskip("lightly_modelrepo_client._transport")
tritonclient_utils = pytest.importorskip("tritonclient.utils")
tritonclient_http_utils = pytest.importorskip("tritonclient.http._utils")
geventhttpclient_response = pytest.importorskip("geventhttpclient.response")

URL = "https://genai-api.lightly.ai/lightly-models"
API_KEY = "test-api-key"
# The number of rows the server pads every image to.
ROWS = 4
UPRIGHT = image_orientation.UPRIGHT


class FakeResult:
    """Answers like a tritonclient `InferResult`."""

    def __init__(self, outputs: Mapping[str, np.ndarray]) -> None:
        self._outputs = outputs

    def as_numpy(self, name: str) -> np.ndarray | None:
        return self._outputs.get(name)


class FakeServer:
    """Records the calls of the provider and answers in turn with the given outcomes."""

    def __init__(self, outcomes: Sequence[FakeResult | Exception]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[Call] = []

    def infer(self, call: Call) -> FakeResult:
        self.calls.append(call)
        outcome = self._outcomes[min(len(self.calls), len(self._outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeResponse:
    """Answers like the geventhttpclient response that tritonclient reads."""

    def __init__(self, status_code: int, body: bytes) -> None:
        self.status_code = status_code
        self._body = body

    def read(self) -> bytes:
        return self._body


class TestTritonSam3Provider:
    def test_unavailable_reason(self, monkeypatch: pytest.MonkeyPatch) -> None:
        provider = TritonSam3Provider()

        monkeypatch.delenv(triton_sam3_provider.TRITON_URL_ENV_VAR, raising=False)
        assert provider.unavailable_reason() == (
            "Set the LIGHTLY_STUDIO_SAM3_TRITON_URL environment variable."
        )
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        assert provider.unavailable_reason() is None
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, "localhost:8000")
        assert provider.unavailable_reason() is None

    def test_unavailable_reason__invalid_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, "grpc://localhost:8001")

        assert TritonSam3Provider().unavailable_reason() == (
            "LIGHTLY_STUDIO_SAM3_TRITON_URL must be host:port or start with http:// or https://."
        )

    def test_segment(self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        server = FakeServer(
            outcomes=[
                _build_result(
                    masks=[np.array([[1, 0, 0], [0, 0, 0]]), np.array([[0, 0, 0], [0, 1, 1]])],
                    scores=[0.9, 0.6],
                    size=(2, 3),
                )
            ]
        )
        connect = mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        predictions = TritonSam3Provider().segment(
            image=_make_image(width=3, height=2),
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
        server = FakeServer(outcomes=[_build_result(masks=[], scores=[], size=(1, 2))])
        connect = mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        TritonSam3Provider().segment(
            image=_make_image(width=2, height=1),
            prompt=helpers.make_prompt(text="cat", max_masks=2),
        )

        connect.assert_called_once_with(url=URL, api_key=API_KEY)

    def test_segment__one_client_per_thread(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        servers = [
            FakeServer(outcomes=[_build_result(masks=[], scores=[], size=(1, 2))]) for _ in range(2)
        ]
        connect = mocker.patch.object(triton_sam3_provider, "_connect", side_effect=servers)
        provider = TritonSam3Provider()

        def segment_twice() -> None:
            for _ in range(2):
                provider.segment(
                    image=_make_image(width=2, height=1),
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
        result = _build_result(masks=[mask, mask, mask], scores=[0.9, 0.8, 0.7], size=(1, 2))
        mocker.patch.object(
            triton_sam3_provider, "_connect", return_value=FakeServer(outcomes=[result])
        )

        predictions = TritonSam3Provider().segment(
            image=_make_image(width=2, height=1),
            prompt=helpers.make_prompt(text="cat", max_masks=2),
        )

        assert [prediction.score for prediction in predictions] == pytest.approx([0.9, 0.8])

    def test_segment__exif_orientation_6(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        # Orientation 6 turns the stored 3 x 2 image clockwise into an upright 2 x 3 image.
        upright_mask = np.array([[0, 1], [0, 0], [0, 0]])
        server = FakeServer(
            outcomes=[_build_result(masks=[upright_mask], scores=[0.9], size=(3, 2))]
        )
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        [prediction] = TritonSam3Provider().segment(
            image=_make_image(width=3, height=2, exif_orientation=6),
            prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)]),
        )

        [call] = server.calls
        points = next(tensor for tensor in call.inputs if tensor.name == "POINTS")
        assert points.data.reshape(-1).tolist() == pytest.approx([1.0, 0.0])
        assert prediction.mask.tolist() == [[True, False, False], [False, False, False]]

    def test_segment__exif_orientation_3(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        # Orientation 3 turns the stored image by 180 degrees.
        upright_mask = np.array([[0, 0, 0], [0, 0, 1]])
        server = FakeServer(
            outcomes=[_build_result(masks=[upright_mask], scores=[0.9], size=(2, 3))]
        )
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        [prediction] = TritonSam3Provider().segment(
            image=_make_image(width=3, height=2, exif_orientation=3),
            prompt=helpers.make_prompt(boxes=[BoxPrompt(x_min=0, y_min=0, x_max=3, y_max=1)]),
        )

        [call] = server.calls
        points = next(tensor for tensor in call.inputs if tensor.name == "POINTS")
        assert points.data.reshape(-1).tolist() == pytest.approx([0.0, 0.5, 1.0, 1.0])
        assert prediction.mask.tolist() == [[True, False, False], [False, False, False]]

    def test_segment__large_image(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        # The provider sends the stored 2016 x 1512 image as 1344 x 1008. The mask covers the
        # left half of the sent image.
        sent_mask = np.zeros((1008, 1344), dtype=np.bool_)
        sent_mask[:, :672] = True
        server = FakeServer(
            outcomes=[_build_result(masks=[sent_mask], scores=[0.9], size=(1008, 1344))]
        )
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        [prediction] = TritonSam3Provider().segment(
            image=_make_image(width=2016, height=1512),
            prompt=helpers.make_prompt(points=[PointPrompt(x=500, y=750, positive=True)]),
        )

        [call] = server.calls
        encoded = next(tensor for tensor in call.inputs if tensor.name == "ENCODED")
        with Image.open(io.BytesIO(encoded.data.reshape(-1)[0])) as sent:
            assert sent.size == (1344, 1008)
        points = next(tensor for tensor in call.inputs if tensor.name == "POINTS")
        assert points.data.reshape(-1).tolist() == pytest.approx([500 / 2016, 750 / 1512])
        assert prediction.mask.shape == (1512, 2016)
        assert prediction.mask[:, :1008].all()
        assert not prediction.mask[:, 1008:].any()

    def test_segment__unexpected_size(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        server = FakeServer(outcomes=[_build_result(masks=[], scores=[], size=(3, 2))])
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        with pytest.raises(ProviderError, match="decoded the image to 2x3 pixels, expected 3x2"):
            TritonSam3Provider().segment(
                image=_make_image(width=3, height=2),
                prompt=helpers.make_prompt(text="cat", max_masks=2),
            )

    def test_segment__too_many_points(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        server = FakeServer(outcomes=[_build_result(masks=[], scores=[], size=(1, 2))])
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        with pytest.raises(ProviderNotCalledError, match="at most 8 clicks"):
            TritonSam3Provider().segment(
                image=_make_image(width=2, height=1),
                prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)] * 9),
            )
        assert server.calls == []

    @pytest.mark.parametrize(
        ("error", "message"),
        [
            pytest.param(
                tritonclient_utils.InferenceServerException(
                    msg="POINTS carries 9 per image, at most 8", status="400"
                ),
                "did not accept the prompts",
                id="400",
            ),
            pytest.param(
                tritonclient_utils.InferenceServerException(msg="Unauthorized", status="401"),
                "the API key is missing or wrong",
                id="401",
            ),
            pytest.param(
                tritonclient_utils.InferenceServerException(msg="Forbidden", status="403"),
                "the API key is missing or wrong",
                id="403",
            ),
            pytest.param(
                tritonclient_utils.InferenceServerException(msg="Too Many", status="429"),
                "too many requests",
                id="429",
            ),
            pytest.param(
                tritonclient_http_utils._get_error(
                    FakeResponse(status_code=502, body=b"<html>Bad Gateway</html>")
                ),
                "not available or is starting",
                id="502-html",
            ),
            pytest.param(
                tritonclient_utils.InferenceServerException(msg="Not Found", status="404"),
                "could not segment the image",
                id="404",
            ),
            pytest.param(TimeoutError("timed out"), "did not answer within 60 s", id="timeout"),
            pytest.param(
                ConnectionResetError("reset"),
                "Could not reach the SAM 3 server at https://genai-api",
                id="reset",
            ),
        ],
    )
    def test_segment__server_error(
        self,
        monkeypatch: pytest.MonkeyPatch,
        mocker: MockerFixture,
        error: Exception,
        message: str,
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        mocker.patch.object(
            triton_sam3_provider, "_connect", return_value=FakeServer(outcomes=[error])
        )

        with pytest.raises(ProviderError, match=message) as raised:
            TritonSam3Provider().segment(
                image=_make_image(width=2, height=1),
                prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)]),
            )
        assert not isinstance(raised.value, ProviderNotCalledError)
        # The server text does not reach the API caller.
        assert "html" not in str(raised.value)
        assert "POINTS" not in str(raised.value)

    @pytest.mark.parametrize(
        "error",
        [ConnectionRefusedError("refused"), socket.gaierror("unknown host")],
    )
    def test_segment__unreachable(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture, error: Exception
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        mocker.patch.object(
            triton_sam3_provider, "_connect", return_value=FakeServer(outcomes=[error])
        )

        with pytest.raises(ProviderNotCalledError, match="Could not reach the SAM 3 server"):
            TritonSam3Provider().segment(
                image=_make_image(width=2, height=1),
                prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)]),
            )

    def test_segment__retries_closed_connection(
        self, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
    ) -> None:
        monkeypatch.setenv(triton_sam3_provider.TRITON_URL_ENV_VAR, URL)
        server = FakeServer(
            outcomes=[
                geventhttpclient_response.HTTPConnectionClosed("connection closed"),
                _build_result(masks=[np.array([[1, 0]])], scores=[0.9], size=(1, 2)),
            ]
        )
        mocker.patch.object(triton_sam3_provider, "_connect", return_value=server)

        [prediction] = TritonSam3Provider().segment(
            image=_make_image(width=2, height=1),
            prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)]),
        )

        assert len(server.calls) == 2
        assert prediction.score == pytest.approx(0.9)

    def test_segment__unavailable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv(triton_sam3_provider.TRITON_URL_ENV_VAR, raising=False)

        with pytest.raises(ProviderUnavailableError):
            TritonSam3Provider().segment(
                image=_make_image(width=2, height=1),
                prompt=helpers.make_prompt(points=[PointPrompt(x=0, y=0, positive=True)]),
            )


def test_check_prompt_limits__eight_clicks() -> None:
    triton_sam3_provider.check_prompt_limits(
        prompt=helpers.make_prompt(
            points=[PointPrompt(x=0, y=0, positive=True)] * 6,
            boxes=[BoxPrompt(x_min=0, y_min=0, x_max=1, y_max=1)],
        )
    )


def test_check_prompt_limits__box_counts_as_two_clicks() -> None:
    with pytest.raises(ProviderNotCalledError, match="A box counts as 2 clicks"):
        triton_sam3_provider.check_prompt_limits(
            prompt=helpers.make_prompt(
                points=[PointPrompt(x=0, y=0, positive=True)] * 7,
                boxes=[BoxPrompt(x_min=0, y_min=0, x_max=1, y_max=1)],
            )
        )


def test_check_prompt_limits__too_many_example_boxes() -> None:
    triton_sam3_provider.check_prompt_limits(
        prompt=helpers.make_prompt(
            boxes=[BoxPrompt(x_min=0, y_min=0, x_max=1, y_max=1)] * 8, text="cat", max_masks=16
        )
    )
    with pytest.raises(ProviderNotCalledError, match="at most 8 example boxes"):
        triton_sam3_provider.check_prompt_limits(
            prompt=helpers.make_prompt(
                boxes=[BoxPrompt(x_min=0, y_min=0, x_max=1, y_max=1)] * 9,
                text="cat",
                max_masks=16,
            )
        )


def test_build_inputs__one_object() -> None:
    inputs = triton_sam3_provider.build_inputs(
        encoded=b"image-bytes",
        prompt=helpers.make_prompt(
            points=[PointPrompt(x=10, y=5, positive=False)],
            boxes=[BoxPrompt(x_min=20, y_min=10, x_max=60, y_max=40)],
        ),
        width=100,
        height=50,
        orientation=UPRIGHT,
    )

    assert inputs == {
        "images": [b"image-bytes"],
        "points": [[[0.1, 0.1], [0.2, 0.2], [0.6, 0.8]]],
        "point_labels": [[0, 2, 3]],
    }


def test_build_inputs__instances_with_exemplar_boxes() -> None:
    inputs = triton_sam3_provider.build_inputs(
        encoded=b"image-bytes",
        prompt=helpers.make_prompt(
            boxes=[BoxPrompt(x_min=20, y_min=10, x_max=60, y_max=40)], text="cat", max_masks=16
        ),
        width=100,
        height=50,
        orientation=UPRIGHT,
    )

    assert inputs["images"] == [b"image-bytes"]
    assert inputs["texts"] == ["cat"]
    [[box]] = inputs["box_prompts"]
    assert list(box) == pytest.approx([0.4, 0.5, 0.4, 0.6])


def test_to_object_points() -> None:
    points, labels = triton_sam3_provider.to_object_points(
        points=[PointPrompt(x=50, y=25, positive=True), PointPrompt(x=0, y=0, positive=False)],
        boxes=[],
        width=100,
        height=50,
        orientation=UPRIGHT,
    )

    assert points == [[0.5, 0.5], [0.0, 0.0]]
    assert labels == [1, 0]


def test_to_exemplar_boxes() -> None:
    boxes = triton_sam3_provider.to_exemplar_boxes(
        boxes=[BoxPrompt(x_min=0, y_min=0, x_max=100, y_max=50)],
        width=100,
        height=50,
        orientation=UPRIGHT,
    )

    assert boxes == [[0.5, 0.5, 1.0, 1.0]]


def test_to_exemplar_boxes__transposed() -> None:
    # Orientation 6: the box at the top of the stored image is at the right of the upright one.
    boxes = triton_sam3_provider.to_exemplar_boxes(
        boxes=[BoxPrompt(x_min=0, y_min=0, x_max=100, y_max=10)],
        width=100,
        height=50,
        orientation=image_orientation._ORIENTATIONS[6],
    )

    assert boxes == [pytest.approx([0.9, 0.5, 0.2, 1.0])]


def test_parse_predictions__no_instances() -> None:
    result = _build_result(masks=[], scores=[], size=(1, 1))

    assert (
        triton_sam3_provider.parse_predictions(
            result=result, sent_size=(1, 1), width=1, height=1, orientation=UPRIGHT
        )
        == []
    )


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


def _make_image(width: int, height: int, exif_orientation: int = 1) -> ProviderImage:
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = exif_orientation
    buffer = io.BytesIO()
    Image.new(mode="RGB", size=(width, height)).save(buffer, format="JPEG", exif=exif)
    return helpers.make_image(width=width, height=height, data=buffer.getvalue())


def _build_result(
    masks: Sequence[np.ndarray[Any, Any]], scores: Sequence[float], size: tuple[int, int]
) -> FakeResult:
    """The outputs of `segment_images` for one image, padded to `ROWS` rows like the server.

    `size` is the (height, width) that the server decoded the image to.
    """
    run_counts = np.zeros((1, ROWS), dtype=np.int32)
    padded_scores = np.zeros((1, ROWS), dtype=np.float32)
    runs: list[int] = []
    for row, (mask, score) in enumerate(zip(masks, scores)):
        encoded = RLEDecoderEncoder.encode_row_wise_rle(binary_mask=mask)
        runs.extend(encoded)
        run_counts[0, row] = len(encoded)
        padded_scores[0, row] = score
    return FakeResult(
        outputs={
            "MASK_RUNS": np.array(runs, dtype=np.int32),
            "MASK_RUN_COUNTS": run_counts,
            "SCORES": padded_scores,
            "COUNTS": np.array([len(masks)], dtype=np.int32),
            "SIZES": np.array([size], dtype=np.int32),
        }
    )
