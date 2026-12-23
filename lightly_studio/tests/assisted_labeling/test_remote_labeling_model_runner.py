from __future__ import annotations

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from lightly_studio_serve import labeling_protocol, server
from lightly_studio_serve.labeling import LabelingModel, ModelTask, PredictedAnnotation
from lightly_studio_serve.labeling_protocol import LabelingDescribeResponse, PredictionsResponse
from lightly_studio_serve.protocol import ServerLimits

from lightly_studio.assisted_labeling.provider import (
    ProviderError,
    ProviderImage,
    ProviderNotCalledError,
    ProviderUnavailableError,
)
from lightly_studio.assisted_labeling.remote_labeling_model_runner import (
    RemoteLabelingModelError,
    RemoteLabelingModelRunner,
)
from tests.assisted_labeling import helpers
from tests.assisted_labeling.helpers import StubLabelingModel

URL = "https://labeling.test"
WIDTH = 3
HEIGHT = 2


class _LoadingModel(StubLabelingModel):
    @property
    def ready(self) -> bool:
        return False


class TestRemoteLabelingModelRunner:
    def test_init__base_url_without_trailing_slash(self) -> None:
        requests: list[httpx.Request] = []
        answer = httpx.Response(200, json={"model_id": "m", "predictions": []})
        description = LabelingDescribeResponse(
            model_id="m",
            task=ModelTask.OBJECT_DETECTION,
            class_names=[],
            ready=True,
            limits=ServerLimits(),
        )
        runner = RemoteLabelingModelRunner(
            client=_mock_client(model_id="m", predict_answer=answer, requests=requests),
            base_url=httpx.URL("https://labeling.test/prefix"),
            api_key=None,
            description=description,
        )

        runner.predict(image=_image(), threshold=0.5)

        assert [request.url.path for request in requests] == ["/prefix/v1/labeling/predict"]

    def test_connect(self) -> None:
        model = StubLabelingModel(
            model_id="seg", task=ModelTask.INSTANCE_SEGMENTATION, class_names=["car", "person"]
        )

        runner = RemoteLabelingModelRunner.connect(client=_client(model=model))

        assert runner.model_id == "seg"
        assert runner.task is ModelTask.INSTANCE_SEGMENTATION
        assert runner.class_names == ["car", "person"]

    def test_connect__wrong_api_key(self) -> None:
        client = _client(model=StubLabelingModel(model_id="m"), api_key="secret")

        with pytest.raises(RemoteLabelingModelError) as error_info:
            RemoteLabelingModelRunner.connect(client=client, api_key="wrong")

        assert str(error_info.value) == "The labeling server rejects the API key."

    def test_connect__client_auth_not_sent(self) -> None:
        client = _client(model=StubLabelingModel(model_id="m"), api_key="secret")
        client.auth = httpx.BasicAuth(username="user", password="password")

        runner = RemoteLabelingModelRunner.connect(client=client, api_key="secret")

        assert runner.model_id == "m"

    def test_connect__client_authorization_header_not_sent(self) -> None:
        client = _client(model=StubLabelingModel(model_id="m"), api_key="secret")
        client.headers["Authorization"] = "Bearer secret"

        with pytest.raises(RemoteLabelingModelError, match="rejects the API key"):
            RemoteLabelingModelRunner.connect(client=client)

    def test_connect__url_with_user_info(self) -> None:
        requests: list[httpx.Request] = []

        def answer(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200)

        client = httpx.Client(
            base_url="https://user:secret@labeling.test", transport=httpx.MockTransport(answer)
        )

        with pytest.raises(
            RemoteLabelingModelError, match="must not hold a user name"
        ) as error_info:
            RemoteLabelingModelRunner.connect(client=client, api_key="token")

        assert "secret" not in str(error_info.value)
        assert requests == []

    def test_connect__not_a_labeling_server(self, caplog: pytest.LogCaptureFixture) -> None:
        client = httpx.Client(
            base_url=URL,
            transport=httpx.MockTransport(lambda _request: httpx.Response(404, text="Not Found")),
        )

        with pytest.raises(RemoteLabelingModelError) as error_info:
            RemoteLabelingModelRunner.connect(client=client)

        assert str(error_info.value) == "The labeling server answered 404. See the server log."
        assert "answered 404: Not Found" in caplog.text

    def test_connect__body_not_json(self) -> None:
        client = httpx.Client(
            base_url=URL,
            transport=httpx.MockTransport(lambda _request: httpx.Response(200, text="<html>")),
        )

        with pytest.raises(RemoteLabelingModelError, match="a body that is not JSON"):
            RemoteLabelingModelRunner.connect(client=client)

    def test_connect__body_not_a_description(self) -> None:
        client = httpx.Client(
            base_url=URL,
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(200, json={"model_id": "m"})
            ),
        )

        with pytest.raises(
            RemoteLabelingModelError,
            match=r"not a LabelingDescribeResponse\. Check that the URL names a labeling server\.",
        ):
            RemoteLabelingModelRunner.connect(client=client)

    def test_connect__no_answer(self, caplog: pytest.LogCaptureFixture) -> None:
        def refuse(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        client = httpx.Client(base_url=URL, transport=httpx.MockTransport(refuse))

        with pytest.raises(RemoteLabelingModelError) as error_info:
            RemoteLabelingModelRunner.connect(client=client)

        assert str(error_info.value) == "The labeling server gives no answer: ConnectError."
        assert f"The labeling server at {URL}/v1/labeling/describe gives no answer" in caplog.text

    def test_connect__client_follows_redirects(self) -> None:
        client = TestClient(
            server.create_app(labeling_model=StubLabelingModel(model_id="m")),
            base_url=URL,
            follow_redirects=True,
        )

        with pytest.raises(
            RemoteLabelingModelError,
            match="is refused: The client of the labeling server must not follow redirects",
        ):
            RemoteLabelingModelRunner.connect(client=client)

    def test_connect__other_major_version(self) -> None:
        body = {
            "protocol_version": "2.0",
            "model_id": "m",
            "task": "object_detection",
            "class_names": [],
            "ready": True,
            "limits": {},
        }
        client = httpx.Client(
            base_url=URL,
            transport=httpx.MockTransport(lambda _request: httpx.Response(200, json=body)),
        )

        with pytest.raises(RemoteLabelingModelError, match=r"speaks protocol '2\.0'"):
            RemoteLabelingModelRunner.connect(client=client)

    def test_connect__other_major_version_other_body(self) -> None:
        # A server of protocol 2 can answer a body that is not a v1 description.
        client = httpx.Client(
            base_url=URL,
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(200, json={"protocol_version": "2.0"})
            ),
        )

        with pytest.raises(RemoteLabelingModelError, match=r"speaks protocol '2\.0'"):
            RemoteLabelingModelRunner.connect(client=client)

    def test_predict(self) -> None:
        mask = np.array([[True, False, False], [False, True, True]], dtype=np.bool_)
        model = StubLabelingModel(
            model_id="seg",
            task=ModelTask.INSTANCE_SEGMENTATION,
            class_names=["car"],
            predictions=[
                PredictedAnnotation(
                    class_name="car", box=(0.0, 0.0, 3.0, 2.0), score=0.9, mask=mask
                ),
                PredictedAnnotation(class_name="car", box=(1.0, 0.0, 2.0, 1.0), score=0.6),
            ],
        )
        runner = RemoteLabelingModelRunner.connect(
            client=_client(model=model, api_key="secret"), api_key="secret"
        )

        first, second = runner.predict(image=_image(), threshold=0.25)

        assert model.thresholds == [0.25]
        assert [pil_image.size for pil_image in model.images] == [(WIDTH, HEIGHT)]
        assert (first.class_name, first.box, first.score) == ("car", (0.0, 0.0, 3.0, 2.0), 0.9)
        assert first.mask is not None
        np.testing.assert_array_equal(first.mask, mask)
        assert second == PredictedAnnotation(class_name="car", box=(1.0, 0.0, 2.0, 1.0), score=0.6)

    def test_predict__numpy_threshold(self) -> None:
        model = StubLabelingModel(model_id="m")
        runner = RemoteLabelingModelRunner.connect(client=_client(model=model))

        runner.predict(image=_image(), threshold=np.float64(0.25))

        assert model.thresholds == [0.25]

    def test_predict__image_over_request_limit(self) -> None:
        # The limit is the size of the image file. The request is larger, because it also
        # holds the multipart headers and the threshold.
        image = _image()
        image_size = len(image.read_bytes())
        model = StubLabelingModel(model_id="m")
        client = _client(model=model, limits=ServerLimits(max_request_bytes=image_size))
        runner = RemoteLabelingModelRunner.connect(client=client)

        with pytest.raises(ProviderNotCalledError, match=rf"one request .* \({image_size} bytes\)"):
            runner.predict(image=image, threshold=0.5)

        assert model.images == []

    def test_predict__mask_size_not_image_size(self) -> None:
        # The image has the shape (2, 3), so a mask of shape (3, 2) has the axes swapped.
        # lightly_studio_serve rejects such a mask, so the body comes from a mock server.
        prediction = PredictedAnnotation(
            class_name="car",
            box=(0.0, 0.0, 2.0, 3.0),
            score=0.9,
            mask=np.ones((3, 2), dtype=np.bool_),
        )
        body = PredictionsResponse(
            model_id="seg",
            predictions=[labeling_protocol.to_wire_prediction(prediction=prediction)],
        )
        client = _mock_client(
            model_id="seg", predict_answer=httpx.Response(200, json=body.model_dump(mode="json"))
        )
        runner = RemoteLabelingModelRunner.connect(client=client)

        with pytest.raises(ProviderError, match="mask that is not valid: mask_png has the size"):
            runner.predict(image=_image(), threshold=0.5)

    def test_predict__model_error(self, caplog: pytest.LogCaptureFixture) -> None:
        model = StubLabelingModel(model_id="m", error=RuntimeError("secret output"))
        runner = RemoteLabelingModelRunner.connect(client=_client(model=model))

        with pytest.raises(ProviderError) as error_info:
            runner.predict(image=_image(), threshold=0.5)

        assert str(error_info.value) == "The labeling server answered 500. See the server log."
        assert "The labeling model raised RuntimeError" in caplog.text

    def test_predict__model_not_ready(self) -> None:
        runner = RemoteLabelingModelRunner.connect(
            client=_client(model=_LoadingModel(model_id="m"))
        )

        with pytest.raises(ProviderUnavailableError) as error_info:
            runner.predict(image=_image(), threshold=0.5)

        assert str(error_info.value) == "The labeling server is not ready. Try again later."

    @pytest.mark.parametrize(
        ("status_code", "error_type", "message"),
        [
            (307, ProviderError, "The labeling server answered 307. See the server log."),
            (
                413,
                ProviderNotCalledError,
                "The request is larger than the labeling server accepts.",
            ),
            (422, ProviderNotCalledError, "The labeling server cannot decode the image."),
            (429, ProviderUnavailableError, "The labeling server is busy. Try again later."),
        ],
    )
    def test_predict__status_not_ok(
        self, status_code: int, error_type: type[Exception], message: str
    ) -> None:
        # The body is a valid answer for the model, so only the status can fail the call.
        answer = httpx.Response(status_code, json={"model_id": "m", "predictions": []})
        runner = RemoteLabelingModelRunner.connect(
            client=_mock_client(model_id="m", predict_answer=answer)
        )

        with pytest.raises(error_type) as error_info:
            runner.predict(image=_image(), threshold=0.5)

        assert type(error_info.value) is error_type
        assert str(error_info.value) == message

    def test_predict__client_changed_after_connect(self) -> None:
        requests: list[httpx.Request] = []
        redirect = httpx.Response(307, headers={"Location": "https://other.test/predict"})
        client = _mock_client(model_id="m", predict_answer=redirect, requests=requests)
        runner = RemoteLabelingModelRunner.connect(client=client)
        client.base_url = httpx.URL("https://other.test")
        client.follow_redirects = True

        with pytest.raises(ProviderError):
            runner.predict(image=_image(), threshold=0.5)

        assert [request.url.host for request in requests] == ["labeling.test", "labeling.test"]

    def test_predict__server_changed_model(self) -> None:
        client = _mock_client(
            model_id="old",
            predict_answer=httpx.Response(200, json={"model_id": "new", "predictions": []}),
        )
        runner = RemoteLabelingModelRunner.connect(client=client)

        with pytest.raises(ProviderError, match="answered for a model other than 'old'"):
            runner.predict(image=_image(), threshold=0.5)


def _client(
    model: LabelingModel, api_key: str | None = None, limits: ServerLimits | None = None
) -> httpx.Client:
    """Return a client that drives a labeling server in this process."""
    return TestClient(
        server.create_app(labeling_model=model, api_key=api_key, limits=limits),
        base_url=URL,
        follow_redirects=False,
        raise_server_exceptions=False,
    )


def _mock_client(
    model_id: str, predict_answer: httpx.Response, requests: list[httpx.Request] | None = None
) -> httpx.Client:
    """Return a client whose server describes ``model_id``, then answers ``predict_answer``.

    The server adds each request that it gets to ``requests``, if the test gives a list.
    """
    description = LabelingDescribeResponse(
        model_id=model_id,
        task=ModelTask.OBJECT_DETECTION,
        class_names=[],
        ready=True,
        limits=ServerLimits(),
    )

    def answer(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        if request.url.path == labeling_protocol.LABELING_DESCRIBE_PATH:
            return httpx.Response(200, json=description.model_dump(mode="json"))
        return predict_answer

    return httpx.Client(base_url=URL, transport=httpx.MockTransport(answer))


def _image() -> ProviderImage:
    return helpers.make_image(
        width=WIDTH, height=HEIGHT, data=helpers.png_bytes(width=WIDTH, height=HEIGHT)
    )
