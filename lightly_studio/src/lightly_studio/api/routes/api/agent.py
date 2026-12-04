"""API routes of the AI agent chat."""

from __future__ import annotations

import logging
from collections.abc import Generator, Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openai import OpenAI
from pydantic import BaseModel, Field

from lightly_studio.agent import agent_loop, overview_request
from lightly_studio.agent.agent_events import AgentEvent, AgentStreamLine, TurnErrorEvent
from lightly_studio.agent.agent_tool import AgentContext
from lightly_studio.agent.chat_messages import AgentMessage
from lightly_studio.agent.llm_client import AgentLLMError, ChatModel, OpenAIChatModel
from lightly_studio.agent.result_store import default_result_store
from lightly_studio.api.routes.api.collection import get_and_validate_collection_id
from lightly_studio.api.routes.api.status import (
    HTTP_STATUS_BAD_REQUEST,
    HTTP_STATUS_SERVICE_UNAVAILABLE,
)
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.dataset import env
from lightly_studio.models.collection import CollectionTable, SampleType
from lightly_studio.plugins.operator_registry import operator_registry

# How long one call of the language model may take. A model that calls tools can think for a
# while before it answers.
_LLM_TIMEOUT_SECONDS = 120.0

# The Lightly GenAI gateway reads the key from this header, not from "Authorization".
_GATEWAY_API_KEY_HEADER = "X-Gravitee-Api-Key"
# The SDK requires an API key, but the gateway ignores the "Authorization" header.
_UNUSED_SDK_API_KEY = "unused"

# The text of a turn error that has no known cause. The server log has the details.
_UNEXPECTED_ERROR = "The agent stopped because of an internal error. See the server log."

logger = logging.getLogger(__name__)

agent_router = APIRouter()


class NdjsonStreamingResponse(StreamingResponse):
    """A stream of JSON objects, one per line.

    The media type is a class attribute, so the OpenAPI schema shows it for the route.
    """

    media_type = "application/x-ndjson"


class AgentChatRequest(BaseModel):
    """Request of one agent turn."""

    messages: list[AgentMessage] = Field(
        min_length=1,
        description=(
            "The transcript of earlier turns as the server returned it, then the new user message."
        ),
    )
    selected_sample_ids: list[UUID] = Field(
        default_factory=list, description="The samples that the user selected in the GUI."
    )


def get_chat_model() -> Generator[ChatModel, None, None]:
    """Create the chat model of one request.

    Raises:
        HTTPException: 503 if no LLM API key or no agent model is set.
    """
    api_key = env.LIGHTLY_STUDIO_LLM_API_KEY
    model = env.LIGHTLY_STUDIO_AGENT_MODEL
    if not api_key or not model:
        raise HTTPException(
            status_code=HTTP_STATUS_SERVICE_UNAVAILABLE,
            detail=(
                "The AI agent is off. Set LIGHTLY_STUDIO_LLM_API_KEY and "
                "LIGHTLY_STUDIO_AGENT_MODEL to switch it on."
            ),
        )
    with OpenAI(
        base_url=env.LIGHTLY_STUDIO_LLM_BASE_URL,
        api_key=_UNUSED_SDK_API_KEY,
        default_headers={_GATEWAY_API_KEY_HEADER: api_key},
        timeout=_LLM_TIMEOUT_SECONDS,
    ) as client:
        yield OpenAIChatModel(
            client=client,
            model=model,
            reasoning_effort=env.LIGHTLY_STUDIO_AGENT_REASONING_EFFORT,
        )


@agent_router.post(
    "/collections/{collection_id}/agent/chat",
    response_class=NdjsonStreamingResponse,
    responses={
        200: {
            "model": AgentStreamLine,
            "description": "The events of the turn, one JSON object per line.",
        }
    },
)
def agent_chat(
    session: SessionDep,
    collection: Annotated[CollectionTable, Depends(get_and_validate_collection_id)],
    chat_model: Annotated[ChatModel, Depends(get_chat_model)],
    request: AgentChatRequest,
) -> NdjsonStreamingResponse:
    """Answer a chat message. The agent can search, select and tag samples.

    The answer streams the events of the turn while the agent works. A failure of the
    language model after the stream started arrives as a ``turn_error`` event.

    Raises:
        HTTPException: 400 if the collection is not an image collection.
    """
    _require_image_collection(collection=collection)
    context = AgentContext(
        session=session,
        collection=collection,
        selected_sample_ids=request.selected_sample_ids,
        result_store=default_result_store,
        operator_registry=operator_registry,
    )
    if overview_request.is_overview_request(history=request.messages):
        events = overview_request.stream_overview(context=context)
    else:
        events = agent_loop.stream_agent_turn(
            chat_model=chat_model, context=context, history=request.messages
        )
    return NdjsonStreamingResponse(_to_lines(events=events))


def _require_image_collection(collection: CollectionTable) -> None:
    if collection.sample_type != SampleType.IMAGE:
        raise HTTPException(
            status_code=HTTP_STATUS_BAD_REQUEST,
            detail="The AI agent supports only image collections.",
        )


def _to_lines(events: Iterator[AgentEvent]) -> Iterator[str]:
    """Write each event as one line of JSON. A failure becomes the last event.

    The response status is already sent when the stream starts, so the stream must report
    every failure itself. Otherwise the GUI sees only a connection that stops.
    """
    try:
        for event in events:
            yield event.model_dump_json() + "\n"
    except AgentLLMError as exc:
        yield TurnErrorEvent(detail=str(exc)).model_dump_json() + "\n"
    except Exception:
        logger.exception("The agent turn failed.")
        yield TurnErrorEvent(detail=_UNEXPECTED_ERROR).model_dump_json() + "\n"
