"""Sends streamed chat completion requests with tools to an OpenAI-compatible LLM API.

The agent loop depends only on the ``ChatModel`` protocol, so a test can replace the network
with a scripted model.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from http import HTTPStatus
from typing import Any, Protocol

import openai
from openai import OpenAI

from lightly_studio.agent.chat_messages import AgentMessage
from lightly_studio.agent.chat_stream import ModelDelta, StreamAssembler

# The longest error text from the LLM API that an exception repeats.
_MAX_DETAIL_CHARS = 1000


class AgentLLMError(Exception):
    """Raised when the language model gives no usable answer."""


class ChatModel(Protocol):
    """A language model that answers a chat transcript, possibly with tool calls."""

    def stream(
        self, messages: Sequence[AgentMessage], tools: Sequence[dict[str, Any]]
    ) -> Iterator[ModelDelta | AgentMessage]:
        """Stream the next assistant message for the transcript.

        Args:
            messages: The transcript so far, with the system message first.
            tools: The tool definitions in the OpenAI ``tools`` format.

        Returns:
            An iterator over the pieces of text while the model writes them. The last item
            is the complete assistant message. It has text, tool calls, or both.
        """
        ...


class OpenAIChatModel:
    """A ``ChatModel`` that calls one model through the OpenAI SDK."""

    def __init__(self, client: OpenAI, model: str, reasoning_effort: str | None = None) -> None:
        """Send every request through ``client``.

        Args:
            client: The client to send with. It has the base URL and the API key of the LLM
                API. The caller owns it and closes it.
            model: The model ID, for example ``qwen3-32b``.
            reasoning_effort: How much the model reasons before it answers, for example
                ``medium``. ``None`` sends no reasoning setting, so the model default applies.
        """
        self._client = client
        self._model = model
        self._reasoning_effort = reasoning_effort

    def stream(
        self, messages: Sequence[AgentMessage], tools: Sequence[dict[str, Any]]
    ) -> Iterator[ModelDelta | AgentMessage]:
        """Stream the next assistant message for the transcript.

        Args:
            messages: The transcript so far, with the system message first.
            tools: The tool definitions in the OpenAI ``tools`` format.

        Returns:
            An iterator over the pieces of text, then the complete assistant message.

        Raises:
            AgentLLMError: If the LLM API cannot be reached, rejects the request, reports an
                error in the stream, or streams a message that is not complete.
        """
        assembler = StreamAssembler()
        try:
            chunks = self._client.chat.completions.create(
                **self._request_arguments(messages=messages, tools=tools)
            )
            for chunk in chunks:
                # The dictionary keeps the reasoning fields that the SDK types do not declare.
                yield from assembler.add_chunk(chunk=chunk.to_dict())
        except openai.APIStatusError as exc:
            raise AgentLLMError(
                _describe_status(
                    status_code=exc.status_code, provider_message=_error_message(error=exc)
                )
            ) from exc
        except openai.APIConnectionError as exc:
            raise AgentLLMError(f"The LLM API cannot be reached: {exc}") from exc
        except openai.APIError as exc:
            raise AgentLLMError(
                f"The LLM API reported an error: {_error_message(error=exc)}"
            ) from exc
        try:
            message = assembler.message()
        except ValueError as exc:
            raise AgentLLMError(str(exc)) from exc
        yield message

    def _request_arguments(
        self, messages: Sequence[AgentMessage], tools: Sequence[dict[str, Any]]
    ) -> dict[str, Any]:
        arguments: dict[str, Any] = {
            "model": self._model,
            "messages": [message.model_dump(exclude_none=True) for message in messages],
            "stream": True,
        }
        # The OpenAI format rejects an empty tool list.
        if tools:
            arguments["tools"] = list(tools)
        if self._reasoning_effort is not None:
            arguments["reasoning_effort"] = self._reasoning_effort
        return arguments


def _error_message(error: openai.APIError) -> str:
    """Get the error text of the LLM API, without the headers and metadata around it.

    The SDK stores the ``error`` object of a JSON response, or the text of any other
    response, in ``body``. Its ``message`` also has the status code.
    """
    body = error.body
    if isinstance(body, Mapping) and isinstance(body.get("message"), str):
        text = body["message"]
    elif isinstance(body, str) and body:
        text = body
    else:
        text = error.message
    return str(text)[:_MAX_DETAIL_CHARS]


def _describe_status(status_code: int, provider_message: str) -> str:
    """Tell the GUI user why the LLM API rejected the request and what they can do.

    Args:
        status_code: The HTTP status of the LLM API response, never 200.
        provider_message: The error text from the LLM API, for example ``API key expired.``

    Returns:
        A short message for the chat panel.
    """
    if status_code in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        return (
            f"The LLM API rejected the API key: {provider_message} Set a valid key in "
            "LIGHTLY_STUDIO_LLM_API_KEY and restart LightlyStudio."
        )
    if status_code == HTTPStatus.NOT_FOUND:
        return (
            f"The LLM API does not serve the model: {provider_message} Set a model that "
            "GET /v1/models lists in LIGHTLY_STUDIO_AGENT_MODEL and restart LightlyStudio."
        )
    if status_code == HTTPStatus.TOO_MANY_REQUESTS:
        return "The LLM API received too many requests. Wait a moment, then try again."
    return f"The LLM API answered {status_code}: {provider_message}"
