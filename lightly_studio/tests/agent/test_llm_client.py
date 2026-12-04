from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import httpx
import pytest
from openai import OpenAI

from lightly_studio.agent.chat_messages import AgentMessage, ContentDelta, ReasoningDelta
from lightly_studio.agent.llm_client import AgentLLMError, OpenAIChatModel

_TOOLS = [{"type": "function", "function": {"name": "f", "parameters": {}}}]


class TestOpenAIChatModel:
    def test_stream(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return _sse_response(
                chunks=[
                    {"choices": [{"delta": {"reasoning": "Call f."}}]},
                    {"choices": [{"delta": {"content": "Calling."}}]},
                    {
                        "choices": [
                            {
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": 0,
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {"name": "f", "arguments": '{"x": 1}'},
                                        }
                                    ]
                                }
                            }
                        ]
                    },
                ]
            )

        model = _create_model(handler=handler, reasoning_effort="medium")
        items = list(
            model.stream(messages=[AgentMessage(role="user", content="hello")], tools=_TOOLS)
        )

        assert items[:2] == [ReasoningDelta(text="Call f."), ContentDelta(text="Calling.")]
        reply = items[2]
        assert isinstance(reply, AgentMessage)
        assert reply.content == "Calling."
        assert reply.reasoning == "Call f."
        assert reply.tool_calls is not None
        assert reply.tool_calls[0].function.name == "f"
        assert reply.tool_calls[0].function.arguments == '{"x": 1}'
        assert len(items) == 3
        assert len(requests) == 1
        assert requests[0].url == "https://llm.test/v1/chat/completions"
        assert requests[0].headers["X-Gravitee-Api-Key"] == "test-key"
        payload = json.loads(requests[0].content)
        assert payload == {
            "model": "test/model",
            "messages": [{"role": "user", "content": "hello"}],
            "tools": _TOOLS,
            "stream": True,
            "reasoning_effort": "medium",
        }

    def test_stream__no_reasoning_effort(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return _sse_response(chunks=[{"choices": [{"delta": {"content": "Hi"}}]}])

        model = _create_model(handler=handler, reasoning_effort=None)
        list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))

        assert "reasoning_effort" not in json.loads(requests[0].content)

    def test_stream__no_tools(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return _sse_response(chunks=[{"choices": [{"delta": {"content": "Hi"}}]}])

        model = _create_model(handler=handler, reasoning_effort=None)
        list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))

        assert "tools" not in json.loads(requests[0].content)

    def test_stream__sends_reasoning_details_back(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return _sse_response(chunks=[{"choices": [{"delta": {"content": "Ok"}}]}])

        details = [{"type": "reasoning.encrypted", "index": 0, "data": "c2VjcmV0"}]
        model = _create_model(handler=handler, reasoning_effort=None)
        list(
            model.stream(
                messages=[AgentMessage(role="assistant", content="A", reasoning_details=details)],
                tools=[],
            )
        )

        assert json.loads(requests[0].content)["messages"] == [
            {"role": "assistant", "content": "A", "reasoning_details": details}
        ]

    def test_stream__error_status(self) -> None:
        model = _create_model(
            handler=lambda _request: httpx.Response(status_code=500, text="server down")
        )
        with pytest.raises(AgentLLMError, match=r"500.*server down"):
            list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))

    def test_stream__error_status_json(self) -> None:
        body = {
            "error": {
                "message": "Provider overloaded.",
                "code": 503,
                "metadata": {"headers": {"WWW-Authenticate": "Bearer"}},
            }
        }
        model = _create_model(handler=lambda _request: httpx.Response(status_code=503, json=body))
        with pytest.raises(AgentLLMError, match=r"503.*Provider overloaded") as error:
            list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))
        assert "WWW-Authenticate" not in str(error.value)

    def test_stream__invalid_api_key(self) -> None:
        body = {"error": {"message": "API key expired.", "code": 401}}
        model = _create_model(handler=lambda _request: httpx.Response(status_code=401, json=body))
        with pytest.raises(AgentLLMError, match="LIGHTLY_STUDIO_LLM_API_KEY"):
            list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))

    def test_stream__model_not_served(self) -> None:
        body = {"error": {"message": "Unknown model.", "code": 404}}
        model = _create_model(handler=lambda _request: httpx.Response(status_code=404, json=body))
        with pytest.raises(AgentLLMError, match="LIGHTLY_STUDIO_AGENT_MODEL"):
            list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))

    def test_stream__error_in_stream(self) -> None:
        model = _create_model(
            handler=lambda _request: _sse_response(
                chunks=[
                    {"choices": [{"delta": {"content": "Hel"}}]},
                    {"error": {"message": "provider down"}, "choices": []},
                ]
            )
        )
        items = model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[])

        assert next(items) == ContentDelta(text="Hel")
        with pytest.raises(AgentLLMError, match="provider down"):
            next(items)

    def test_stream__incomplete_tool_call(self) -> None:
        model = _create_model(
            handler=lambda _request: _sse_response(
                chunks=[
                    {"choices": [{"delta": {"tool_calls": [{"function": {"arguments": "{}"}}]}}]}
                ]
            )
        )
        with pytest.raises(AgentLLMError, match="without an ID or a name"):
            list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))

    def test_stream__network_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        model = _create_model(handler=handler)
        with pytest.raises(AgentLLMError, match="cannot be reached"):
            list(model.stream(messages=[AgentMessage(role="user", content="hi")], tools=[]))


def _sse_response(chunks: Sequence[dict[str, Any]]) -> httpx.Response:
    lines = [": KEEP-ALIVE"]
    lines.extend(f"data: {json.dumps(chunk)}" for chunk in chunks)
    lines.append("data: [DONE]")
    return httpx.Response(status_code=200, text="\n\n".join(lines) + "\n\n")


def _create_model(handler: Any, reasoning_effort: str | None = None) -> OpenAIChatModel:
    client = OpenAI(
        base_url="https://llm.test/v1",
        api_key="unused",
        default_headers={"X-Gravitee-Api-Key": "test-key"},
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        # The SDK retries a failed request, which makes the error tests slow.
        max_retries=0,
    )
    return OpenAIChatModel(client=client, model="test/model", reasoning_effort=reasoning_effort)
